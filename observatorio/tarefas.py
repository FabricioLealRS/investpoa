"""Atualização automática dos dados (Celery). O agendador chama `verificar_atualizacoes` todo dia às 5h; para cada fonte ligada na gestão,
uma execução vai para a fila e o worker a roda. Cada execução confere se há edição nova antes de baixar: sem novidade, termina na hora.
Também pode ser pedida na gestão (botão "Atualizar agora"). Uma execução por vez. As URLs das fontes ficam em observatorio/extracao/.

  caged  baixa os meses novos do Novo CAGED (MTE) e recarrega o emprego.
  cnpj   se a Receita publicou edição mais nova que a carregada: base geográfica (se faltar), download, carga, geocodificação local e agregação.
  rais   no ano em que a RAIS do ano anterior ficar disponível: baixa e recarrega.
  iss    consulta o painel da Receita Municipal e carrega os agregados quando há uma nova edição.
Os arquivos baixados ficam em var/fontes (fora do Git) e são apagados depois da carga (CNPJ e RAIS); o CAGED fica, pois a carga relê a janela de 21 meses. Nada disto grava CNPJ, nome ou endereço em tabela pública: só agregados."""
import io
import shutil
import time
import traceback
from datetime import date
from pathlib import Path

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from . import models as m

FONTES = {
    'caged': ('CAGED', 'Admissões, desligamentos e salários de admissão (MTE). Mensal.'),
    'cnpj': ('Cadastro CNPJ', 'Empresas ativas, aberturas e saídas por bairro (Receita Federal). Mensal; baixa ~9 GB.'),
    'rais': ('RAIS', 'Vínculos formais e remuneração por setor e bairro (MTE). Anual.'),
    'iss': ('ISS', 'Arrecadação por período, subitem de serviço, bairro e tipo de recolhimento (Receita Municipal). Mensal.'),
}
ESPACO_MINIMO_CNPJ = 30 * 1024 ** 3


class Cancelada(Exception):
    """A execução foi cancelada na gestão: a carga para no próximo aviso que ela escrever."""


class Saida(io.StringIO):
    """Guarda o que os comandos dizem e o copia para a execução a cada poucos segundos, para a gestão mostrar o andamento."""
    def __init__(self, execucao):
        super().__init__()
        self.execucao, self._t = execucao, 0

    def write(self, texto):
        n = super().write(texto)
        if time.time() - self._t > 5:
            self.salvar()
        return n

    def salvar(self):
        self._t = time.time()
        if m.ExecucaoDados.objects.filter(pk=self.execucao.pk, status='cancelada').exists():
            raise Cancelada()
        m.ExecucaoDados.objects.filter(pk=self.execucao.pk).update(saida=self.getvalue()[-30000:])


def _assinatura(pasta):
    pasta = Path(pasta)
    return sorted((str(p.relative_to(pasta)), p.stat().st_size) for p in pasta.rglob('*') if p.is_file()) if pasta.is_dir() else []


def limpar_incompletos(fonte):
    """Apaga os downloads que ficaram pela metade (`*.part`) da fonte, só dentro de FONTES_DIR. Devolve (arquivos, bytes). Os arquivos completos ficam."""
    base = Path(settings.FONTES_DIR).resolve()
    pasta = (base / fonte).resolve()
    if base not in pasta.parents or not pasta.is_dir():
        return 0, 0
    n = total = 0
    for p in pasta.rglob('*.part'):
        if p.is_file():
            total += p.stat().st_size
            p.unlink()
            n += 1
    return n, total


def cancelar(execucao, quem):
    """Marca a execução (na fila ou rodando) como cancelada, libera a fonte para uma nova tentativa e apaga os downloads incompletos.
    Se o processo ainda estiver vivo, ele para no próximo aviso que escrever; se morreu (por exemplo, num deploy), nada mais acontece."""
    if not m.ExecucaoDados.objects.filter(pk=execucao.pk, status__in=('fila', 'rodando')).update(
            status='cancelada', concluida_em=timezone.now(), resumo=f'Cancelada por {quem}.'):
        return None
    n, total = limpar_incompletos(execucao.fonte)
    if n:
        m.ExecucaoDados.objects.filter(pk=execucao.pk).update(resumo=f'Cancelada por {quem}. {n} arquivo(s) incompleto(s) apagado(s) ({total / 1024 ** 2:.0f} MB).')
    return n, total


def _apagar_baixados(pasta, out):
    """Apaga arquivos baixados já carregados (só dentro de FONTES_DIR), para o disco não encher. Em caso de erro nada é apagado: o download retoma."""
    base, pasta = Path(settings.FONTES_DIR).resolve(), Path(pasta).resolve()
    if base not in pasta.parents or not pasta.exists():
        return
    tamanho = sum(f.stat().st_size for f in pasta.rglob('*') if f.is_file())
    shutil.rmtree(pasta)
    out.write(f'Arquivos baixados apagados: {pasta.name} ({tamanho / 1024 ** 3:.1f} GB liberados).\n')


def _caged(out, forcar=False):
    pasta = Path(settings.FONTES_DIR) / 'caged'
    antes = _assinatura(pasta)
    call_command('baixar_fontes', 'caged', meses_caged=24, stdout=out, stderr=out)
    if not forcar and antes == _assinatura(pasta) and m.EdicaoDados.objects.filter(fonte='caged').exists():
        return 'sem_novidade', 'Nenhum arquivo novo do CAGED.'
    call_command('carregar_caged', stdout=out, stderr=out)
    if not m.ResumoCidade.objects.filter(chave='cbo_nomes').exists():
        # Nomes das ocupações (dicionário público do MTE, uns 300 KB): sem eles o boletim e a Rê mostram só o código.
        try:
            call_command('carregar_cbo', baixar=True, stdout=out, stderr=out)
        except Exception as erro:
            out.write(f'Não foi possível carregar os nomes das ocupações ({type(erro).__name__}); o CAGED foi carregado mesmo assim.\n')
    ed = m.EdicaoDados.objects.filter(fonte='caged').first()
    return 'ok', f'CAGED {"reprocessado" if forcar else "atualizado"} até {ed.referencia}.' if ed else 'CAGED atualizado.'


def _cnpj(out, forcar=False):
    from .extracao import fontes
    with fontes.nova_sessao() as sessao:
        disponiveis = fontes.competencias_cnpj(sessao, fontes.descobrir_compartilhamento(sessao))
    if not disponiveis:
        return 'sem_novidade', 'A Receita não listou edições.'
    ed = m.EdicaoDados.objects.filter(fonte='cnpj').first()
    # Reprocessar refaz a carga e as agregações da edição que já está no ar (se a Receita ainda a oferece), sem esperar uma edição nova.
    nova = ed.referencia if forcar and ed and ed.referencia in disponiveis else disponiveis[0]
    if ed and ed.referencia >= nova and not forcar:
        return 'sem_novidade', f'Já está na edição mais recente ({ed.referencia}).'
    livre = shutil.disk_usage(settings.FONTES_DIR if Path(settings.FONTES_DIR).exists() else settings.BASE_DIR).free
    if livre < ESPACO_MINIMO_CNPJ:
        raise RuntimeError(f'Espaço em disco insuficiente para a edição {nova}: {livre / 1024 ** 3:.0f} GB livres, precisa de 30 GB.')
    kw = {'stdout': out, 'stderr': out}
    if not m.LimiteMunicipal.objects.exists():
        out.write('Base geográfica ausente: baixando malha, CNEFE e eixos…\n')
        call_command('baixar_fontes', 'malha', 'cnefe', 'eixos', **kw)
        call_command('carregar_malha', **kw)
        call_command('carregar_enderecos', **kw)
    call_command('baixar_fontes', 'cnpj', competencia=nova, **kw)
    call_command('carregar_cnpj', competencia=nova, **kw)
    call_command('geocodificar', **kw)
    call_command('agregar_empresas', **kw)
    call_command('comparar_aberturas', competencia=nova, **kw)
    # Carga concluída: o site só usa os agregados. Esvazia estabelecimentos/empresas/Simples (têm CEP, logradouro e ponto) e apaga os arquivos
    # baixados. Ficam o CNEFE, os eixos e o cache de geocodificação (endereços públicos), que poupam trabalho no mês seguinte.
    call_command('limpar_trabalho', manter_geocodificacao=True, **kw)
    _apagar_baixados(Path(settings.FONTES_DIR) / 'cnpj', out)
    return 'ok', f'Cadastro CNPJ {"reprocessado" if forcar else "atualizado"} na edição {nova}; arquivos baixados apagados.'


def _rais(out):
    ano = date.today().year - 1
    ed = m.EdicaoDados.objects.filter(fonte='rais').first()
    if ed and str(ed.referencia)[:4].isdigit() and int(str(ed.referencia)[:4]) >= ano:
        return 'sem_novidade', f'RAIS {ed.referencia} já carregada.'
    kw = {'stdout': out, 'stderr': out}
    try:
        call_command('baixar_fontes', 'rais', ano_rais=ano, **kw)
    except Exception as erro:  # a RAIS do ano anterior só sai no segundo semestre: sem arquivo ainda, não é falha
        return 'sem_novidade', f'RAIS {ano} ainda não disponível ({str(erro)[:150]}).'
    call_command('carregar_rais', ano=ano, **kw)
    _apagar_baixados(Path(settings.FONTES_DIR) / 'rais' / str(ano), out)
    return 'ok', f'RAIS {ano} carregada; arquivos baixados apagados.'


def _iss(out):
    edicao_anterior = m.EdicaoDados.objects.filter(fonte='iss').first()
    kw = {'stdout': out, 'stderr': out}
    call_command('baixar_fontes', 'iss', **kw)
    call_command('carregar_iss', **kw)
    edicao = m.EdicaoDados.objects.get(fonte='iss')
    if edicao_anterior and edicao_anterior.carregada_em == edicao.carregada_em:
        return 'sem_novidade', f'ISS já está na edição disponível ({edicao.referencia}).'
    return 'ok', f'ISS atualizado até {edicao.referencia}.'


EXECUTORES = {'caged': _caged, 'cnpj': _cnpj, 'rais': _rais, 'iss': _iss}
REPROCESSAVEIS = ('caged', 'cnpj')   # aceitam refazer a carga da edição que já está no ar


def enfileirar(fonte, origem, reprocessar=False):
    """Envia uma execução nova ou recupera a mesma execução que ainda está na fila."""
    if fonte not in EXECUTORES:
        return None
    pendentes = m.ExecucaoDados.objects.filter(
        fonte=fonte, criada_em__gte=timezone.now() - timezone.timedelta(hours=36),
    )
    if pendentes.filter(status='rodando').exists():
        return None
    e = pendentes.filter(status='fila').first()
    if e is None:
        e = m.ExecucaoDados.objects.create(fonte=fonte, origem=origem, reprocessar=reprocessar)
    elif reprocessar and not e.reprocessar:
        m.ExecucaoDados.objects.filter(pk=e.pk).update(reprocessar=True)
    executar.delay(e.pk)
    return e


@shared_task
def verificar_atualizacoes():
    cfg = m.ConfigAtualizacao.obter()
    return [f for f in EXECUTORES if getattr(cfg, f'auto_{f}') and enfileirar(f, 'automática')]


def _atualizar_boletins(out):
    """Dados novos: as edições publicadas do boletim se refazem sozinhas. Não envia e-mail."""
    from . import boletim
    try:
        meses = boletim.atualizar_publicadas()
        if meses:
            out.write(f'Boletim: edições publicadas atualizadas ({", ".join(meses)}); nenhum e-mail reenviado.\n')
    except Exception as erro:  # a atualização dos dados não falha por causa do boletim
        out.write(f'Boletim: não foi possível atualizar as edições publicadas ({type(erro).__name__}).\n')


@shared_task
def enviar_boletim_edicao(mes):
    """Envia por e-mail a edição publicada do mês (uma só vez por mês)."""
    from . import boletim
    edicao = m.EdicaoBoletim.objects.filter(mes=mes).first()
    if edicao is None:
        return 'sem edição publicada'
    envio, enviado = boletim.enviar_edicao(edicao)
    return f'{envio.destinatarios} enviados, {envio.falhas} falhas' if enviado else 'já enviado'


@shared_task
def executar(execucao_id):
    na_fila = m.ExecucaoDados.objects.filter(pk=execucao_id, status='fila')
    e = na_fila.first()
    if e is None:
        return 'ignorada'
    if m.ExecucaoDados.objects.filter(status='rodando', iniciada_em__gte=timezone.now() - timezone.timedelta(hours=36)).exclude(pk=e.pk).exists():
        # uma por vez: tenta de novo em 10 min
        executar.apply_async(args=[e.pk], countdown=600)
        return 'aguardando'
    e.status, e.iniciada_em = 'rodando', timezone.now()
    if not na_fila.update(status=e.status, iniciada_em=e.iniciada_em):
        return 'ignorada'
    out = Saida(e)
    try:
        e.status, e.resumo = EXECUTORES[e.fonte](out, forcar=True) if e.reprocessar and e.fonte in REPROCESSAVEIS else EXECUTORES[e.fonte](out)
        if e.status == 'ok':
            cache.clear()
            _atualizar_boletins(out)
    except Cancelada:
        limpar_incompletos(e.fonte)
        m.ExecucaoDados.objects.filter(pk=e.pk).update(saida=out.getvalue()[-30000:] + '\nCancelada na gestão.\n')
        return 'cancelada'
    except Exception as erro:
        e.status, e.resumo = 'erro', f'{type(erro).__name__}: {erro}'[:300]
        out.write('\n' + traceback.format_exc())
    if m.ExecucaoDados.objects.filter(pk=e.pk, status='cancelada').exists():
        return 'cancelada'
    e.saida, e.concluida_em = out.getvalue()[-30000:], timezone.now()
    e.save(update_fields=['status', 'resumo', 'saida', 'concluida_em'])
    return e.status
