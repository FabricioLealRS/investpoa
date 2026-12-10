"""Rê, a assistente do Invest POA. Liga o roteador ao Django: indicadores lidos do banco, cota diária e registro de uso em UsoAssistente.

Variáveis do .env (todas opcionais):
  ANTHROPIC_API_KEY                 sem ela, a camada 3 fica desligada
  INVESTPOA_MODELO_CLAUDE           padrão claude-sonnet-5-5
  INVESTPOA_MODELO_ABERTO_URL / _MODELO / _KEY   servidor compatível com a API da OpenAI (Ollama, vLLM)
  INVESTPOA_LIMITE_CLAUDE           consultas por usuário e dia (padrão 10)
  INVESTPOA_TETO_CLAUDE             consultas do site inteiro por dia (padrão 200)
"""
import hashlib
import logging
import os
import threading

from django.core.cache import cache
from django.db.models import Max, Sum
from django.utils import timezone

from . import models as m
from .compreensao import carregar_definicoes
from .roteador import (Camada, ClaudeAPI, Dado, Indicador, ModeloAbertoHTTP, Parametros, Roteador)

log = logging.getLogger('investpoa.assistente')

FONTES = {'cnpj': 'Cadastro CNPJ (Receita Federal)', 'censo': 'Censo 2022 (IBGE)', 'rais': 'RAIS (MTE)', 'caged': 'Novo CAGED (MTE)'}


def _int(nome, padrao):
    try:
        return int(os.environ.get(nome, padrao))
    except ValueError:
        return padrao


# --------------------------------------------------------------------------- cota e registro

class CotaBanco:
    """Cota por usuário/dia e teto do site/dia, contados em UsoAssistente (vale para todos os workers)."""

    def __init__(self):
        self.limites = {Camada.CLAUDE: _int('INVESTPOA_LIMITE_CLAUDE', 10)}
        self.tetos = {Camada.CLAUDE: _int('INVESTPOA_TETO_CLAUDE', 200)}

    def reservar(self, usuario_id, camada):
        hoje = timezone.localdate()
        linha = m.UsoAssistente.objects.create(usuario=usuario_id, dia=hoje, camada=int(camada), motivo='reserva')
        base = m.UsoAssistente.objects.filter(dia=hoje, camada=int(camada))
        # Cria primeiro e confere depois: duas requisições simultâneas não passam juntas do limite.
        if base.filter(usuario=usuario_id).count() > self.limites[camada] or base.count() > self.tetos[camada]:
            linha.delete()
            return False
        return True

    def devolver(self, usuario_id, camada):
        ultima = (m.UsoAssistente.objects.filter(usuario=usuario_id, dia=timezone.localdate(),
                                                 camada=int(camada), motivo='reserva')
                  .order_by('-id').first())
        if ultima:
            ultima.delete()


def registrar_uso(resposta, usuario_id):
    dados = dict(camada=int(resposta.camada), motivo=resposta.motivo[:200], ms=int(resposta.ms),
                 tokens_in=resposta.tokens_in, tokens_out=resposta.tokens_out)
    hoje = timezone.localdate()
    if resposta.camada >= Camada.CLAUDE and usuario_id:
        # Completa a linha da reserva (que já conta na cota) em vez de criar outra.
        reserva = m.UsoAssistente.objects.filter(usuario=usuario_id, dia=hoje, camada=int(resposta.camada),
                                                 motivo='reserva').order_by('-id').first()
        if reserva:
            m.UsoAssistente.objects.filter(pk=reserva.pk).update(**dados)
            return
    m.UsoAssistente.objects.create(usuario=usuario_id or '', dia=hoje, **dados)


# --------------------------------------------------------------------------- indicadores

def _versao():
    """Muda a cada carga de dados; invalida o cache das consultas."""
    v = cache.get('assistente:versao')
    if v is None:
        ultima = m.EdicaoDados.objects.aggregate(u=Max('carregada_em'))['u']
        v = ultima.isoformat() if ultima else 'sem-dados'
        cache.set('assistente:versao', v, 60)
    return v


def _edicao(fonte):
    e = m.EdicaoDados.objects.filter(fonte=fonte).first()
    if not e:
        return FONTES[fonte], '', ''
    return FONTES[fonte], e.referencia, e.gerada_em.strftime('%d/%m/%Y') if e.gerada_em else ''


def _dado(valor, unidade, fonte, periodo=None, nota=''):
    """None (sem informação) continua None; nunca vira zero."""
    if valor is None:
        return None
    nome, ref, gerada = _edicao(fonte)
    return Dado(valor, (unidade + nota).strip(), nome, gerada, periodo or ref)


def _bairro(p):
    return m.Bairro.objects.filter(nome=p.bairro).first()


def _soma(campo):
    return m.Bairro.objects.exclude(**{campo: None}).aggregate(s=Sum(campo))['s']


def _resumo(chave):
    r = m.ResumoCidade.objects.filter(chave=chave).first()
    return r.dados if r else {}


def _campo_bairro(campo, unidade, fonte, soma_cidade=False, chave_cidade=None):
    """Indicador que vem de uma coluna de Bairro; na cidade usa o resumo ou, se pedido, a soma dos bairros."""
    def consulta(p):
        if p.bairro:
            b = _bairro(p)
            return _dado(getattr(b, campo) if b else None, unidade, fonte)
        if chave_cidade:
            return _dado(_resumo(chave_cidade[0]).get(chave_cidade[1]), unidade, fonte)
        if soma_cidade:
            return _dado(_soma(campo), unidade, fonte, nota=' (soma dos bairros)')
        return None
    return consulta


def _serie(campo):
    """Empresas ativas / aberturas em um ano do panorama."""
    def consulta(p):
        qs = m.SerieEmpresasAno.objects.filter(ano=p.ano)
        if p.bairro:
            qs = qs.filter(bairro__nome=p.bairro)
        valor = qs.aggregate(s=Sum(campo))['s']
        return _dado(valor, 'empresas', 'cnpj', periodo=str(p.ano),
                     nota='' if p.bairro else ' (soma dos bairros)')
    return consulta


def _empresas_ativas(p):
    if p.ano:
        return _serie('ativas')(p)
    if p.bairro:
        return _campo_bairro('ativas', 'empresas ativas', 'cnpj')(p)
    return _dado(_resumo('mapa').get('total_ativas'), 'empresas ativas', 'cnpj')


def _aberturas(p):
    if p.ano:
        return _serie('aberturas')(p)
    return _campo_bairro('aberturas_12m', 'aberturas', 'cnpj', soma_cidade=True)(p)


def _por_mil(p):
    if p.bairro:
        b = _bairro(p)
        if b and b.ativas is not None and b.populacao:
            return _dado(round(1000 * b.ativas / b.populacao, 1), 'empresas por mil moradores', 'cnpj')
        return None
    r = _resumo('mapa')
    if r.get('total_ativas') is not None and r.get('populacao'):
        return _dado(round(1000 * r['total_ativas'] / r['populacao'], 1), 'empresas por mil moradores', 'cnpj')
    return None


def _emprego_bairro(campo, unidade):
    def consulta(p):
        if p.bairro:
            e = (m.EmpregoBairro.objects.filter(bairro__nome=p.bairro).exclude(**{campo: None})
                 .order_by('-ano').first())
            return _dado(getattr(e, campo) if e else None, unidade, 'rais', periodo=str(e.ano) if e else None)
        return None
    return consulta


def _vinculos(p):
    if p.bairro:
        return _emprego_bairro('vinculos', 'vínculos')(p)
    return _dado(_resumo('emprego').get('vinculos_ativos'), 'vínculos formais', 'rais',
                 periodo=str(_resumo('emprego').get('ano_rais') or ''))


def _remuneracao(p):
    if p.bairro:
        return _emprego_bairro('remuneracao_media', 'R$')(p)
    return _dado(_resumo('remuneracao').get('media'), 'R$', 'rais')


MESES_ABREV = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def _mes_txt(ano_mes):
    """'2026-10' -> 'out/2026'."""
    try:
        a, mes = ano_mes.split('-')
        return f'{MESES_ABREV[int(mes) - 1]}/{a}'
    except (AttributeError, ValueError, IndexError):
        return str(ano_mes or '')


def _ocupacoes(p):
    """As ocupações (CBO) que mais contrataram em Porto Alegre nos últimos 12 meses: lista de [nome, admissões, salário mediano].
    O CAGED por ocupação só existe para a cidade inteira, então o bairro não muda o resultado."""
    r = m.ResumoCidade.objects.filter(chave='caged_ocupacoes').first()
    if not r or not r.dados.get('ocupacoes'):
        return None
    nomes = (m.ResumoCidade.objects.filter(chave='cbo_nomes').first() or m.ResumoCidade(dados={})).dados.get('nomes', {})
    itens = [[nomes.get(o[0]) or f'Ocupação CBO {o[0][:4]}-{o[0][4:]}', o[1], o[3]] for o in r.dados['ocupacoes'][:10]]
    periodo = f"{_mes_txt(r.dados.get('inicio'))} a {_mes_txt(r.dados.get('fim'))}"
    nome, _, gerada = _edicao('caged')
    return Dado(itens, 'admissões', nome, gerada, periodo)


def _empresas_setor(p):
    """Empresas ativas de uma seção da CNAE. Seção ausente num bairro com seções gravadas é zero; sem seções, sem informação."""
    if not p.setor:
        return None
    if p.bairro:
        b = _bairro(p)
        secoes = (b.secoes if b else None) or {}
        return _dado(secoes.get(p.setor, 0) if secoes else None, 'empresas ativas', 'cnpj')
    total, algum = 0, False
    for secoes in m.Bairro.objects.values_list('secoes', flat=True):
        if secoes:
            algum, total = True, total + (secoes.get(p.setor) or 0)
    return _dado(total if algum else None, 'empresas ativas', 'cnpj', nota=' (soma dos bairros)')


def _empregos_setor(p):
    if not p.setor:
        return None
    if p.bairro:
        e = m.EmpregoBairro.objects.filter(bairro__nome=p.bairro).exclude(secoes={}).order_by('-ano').first()
        if not e or not e.secoes:
            return None
        return _dado(e.secoes.get(p.setor, 0), 'vínculos', 'rais', periodo=str(e.ano))
    s = m.SetorEmprego.objects.filter(secao_id=p.setor).first()
    return _dado(s.vinculos if s else None, 'vínculos formais', 'rais', periodo=str(_resumo('emprego').get('ano_rais') or ''))


def _salario_setor(p):
    if not p.setor:
        return None
    s = m.SetorEmprego.objects.filter(secao_id=p.setor).first()
    return _dado(s.rem_media if s else None, 'R$', 'rais', periodo=str(_resumo('emprego').get('ano_rais') or ''))


def indicadores():
    I = Indicador
    lista = [
        I('empresas_setor', 'Empresas ativas do setor', ['empresas do setor', 'empresas de setor'], _empresas_setor,
          exige_setor=True, ranking=False, tipo='conta', proximo='empregos_setor',
          modelo='Em {onde}, há {valor} empresas ativas no setor de {setor}. A conta inclui MEI, e parte deles presta serviço a outra empresa.'
                 '|{onde} tem {valor} empresas ativas em {setor}, contando também os MEI (parte deles presta serviço a outra empresa).',
          pergunta='Quantas empresas de {setor} há em {onde}?'),
        I('empregos_setor', 'Empregos formais do setor', ['empregos do setor', 'vinculos do setor'], _empregos_setor,
          exige_setor=True, ranking=False, tipo='conta', proximo='salario_setor',
          modelo='Em {onde}, o setor de {setor} tem {valor} empregos formais ({ano}).|{setor_cap} soma {valor} empregos formais em {onde} ({ano}).',
          pergunta='Quantos empregos formais em {setor} há em {onde}?',
          nota_bairro='Por bairro, o emprego é contado no endereço de quem emprega.'),
        I('salario_setor', 'Remuneração média do setor', ['salario do setor', 'remuneracao do setor'], _salario_setor,
          exige_setor=True, so_cidade=True, ranking=False, tipo='taxa', proximo='empregos_setor',
          modelo='Em Porto Alegre, quem tem carteira assinada em {setor} ganha, em média, {valor} ({ano}).',
          pergunta='Quanto ganha, em média, quem trabalha em {setor} em Porto Alegre?'),
        I('ocupacoes', 'Ocupações que mais contrataram',
          ['profissao', 'profissoes', 'ocupacao', 'ocupacoes', 'cargo', 'cargos', 'funcao', 'funcoes', 'profissoes mais contratadas',
           'profissoes que mais contratam', 'ocupacoes que mais contratam', 'cargos que mais contratam', 'profissoes com mais vagas',
           'profissoes que mais empregam', 'principais profissoes', 'profissoes mais comuns', 'cargos mais comuns',
           'o que mais contrata', 'quais profissoes mais contratam', 'quais ocupacoes mais contratam'],
          _ocupacoes, so_cidade=True, ranking=False, pergunta='Quais profissões mais contrataram em Porto Alegre?',
          pistas=['contratando', 'contratacao', 'contratacoes', 'admissoes', 'contrata']),
        I('empresas_ativas', 'Empresas ativas',
          ['empresas', 'quantas empresas', 'numero de empresas', 'total de empresas', 'negocios', 'quantos negocios',
           'empresas existentes', 'empresas funcionando', 'empresas registradas', 'cnpjs ativos', 'estabelecimentos'],
          _empresas_ativas, aceita_ano=True,
          modelo='Em {onde}, há {valor} empresas ativas{periodo}.|{onde} conta com {valor} empresas ativas{periodo}.', proximo='aberturas', tipo='conta',
          pergunta='Quantas empresas ativas há em {onde}?', pistas=['firma', 'firmas', 'cnpj', 'cnpjs', 'empreendimentos', 'empreendedores']),
        I('aberturas', 'Aberturas de empresas em 12 meses',
          ['aberturas', 'abertura', 'empresas abertas', 'novas empresas', 'empresas novas', 'aberturas em 12 meses',
           'abriram', 'empresas abriram', 'novos negocios', 'negocios abertos', 'empresas criadas', 'empresas abertas no ano'],
          _aberturas, aceita_ano=True,
          modelo='Em {onde}, foram abertas {valor} empresas{recorte}.|{onde} registrou {valor} aberturas de empresas{recorte}.', proximo='empresas_ativas', tipo='conta',
          pergunta='Quantas empresas abriram em {onde} nos últimos 12 meses?', pistas=['crescendo', 'crescimento', 'abrindo', 'surgindo']),
        I('empresas_por_mil', 'Empresas por mil moradores',
          ['densidade empresarial', 'empresas por habitante', 'empresas por mil habitantes', 'densidade de empresas'],
          _por_mil,
          modelo='Em {onde}, são cerca de {valor} empresas para cada mil moradores.|A densidade empresarial de {onde} é de cerca de {valor} empresas por mil moradores.', proximo='empresas_ativas', tipo='taxa',
          pergunta='Quantas empresas há por mil moradores em {onde}?', pistas=['densidade', 'proporcao']),
        I('idade_empresas', 'Idade média das empresas',
          ['idade das empresas', 'idade media', 'empresas antigas', 'tempo de existencia das empresas', 'ha quanto tempo existem'],
          _campo_bairro('idade_media_empresas', 'anos', 'cnpj', chave_cidade=('mapa', 'idade_media_empresas_cidade')),
          modelo='As empresas de {onde} têm, em média, {valor} anos de existência.|A idade média das empresas de {onde} é de {valor} anos.', proximo='aberturas', tipo='taxa',
          pergunta='Qual a idade média das empresas em {onde}?', pistas=['antigas', 'tradicionais', 'velhas', 'longevidade']),
        I('populacao', 'População',
          ['habitantes', 'moradores', 'quantas pessoas', 'moram', 'quantas pessoas moram', 'pessoas moram', 'residentes',
           'tamanho da populacao', 'quantos habitantes', 'numero de habitantes'],
          _campo_bairro('populacao', 'habitantes', 'censo', chave_cidade=('mapa', 'populacao')),
          modelo='{onde} tem {valor} habitantes ({ano}).|Segundo o Censo ({ano}), {onde} tem {valor} habitantes.', proximo='renda_media', tipo='conta',
          pergunta='Quantas pessoas moram em {onde}?', pistas=['gente', 'povo', 'populoso', 'populosos', 'pessoas', 'cheio']),
        I('domicilios', 'Domicílios',
          ['casas', 'residencias', 'moradias', 'domicilio', 'quantas casas', 'quantos domicilios', 'numero de domicilios'],
          _campo_bairro('domicilios', 'domicílios', 'censo', soma_cidade=True),
          modelo='Em {onde}, são {valor} domicílios ({ano}).|{onde} reúne {valor} domicílios ({ano}).', proximo='renda_media', tipo='conta',
          pergunta='Quantos domicílios há em {onde}?', pistas=['apartamentos', 'familias', 'lares']),
        I('renda_media', 'Renda média do responsável pelo domicílio',
          ['renda media', 'renda', 'rendimento', 'rendimento medio', 'renda do responsavel', 'renda das familias', 'renda familiar'],
          _campo_bairro('renda_media', 'R$', 'censo', chave_cidade=('mapa', 'renda_media_cidade')),
          modelo='Em {onde}, o responsável pelo domicílio ganha, em média, {valor} ({ano}).|A renda média do responsável pelo domicílio em {onde} é de {valor} ({ano}).', proximo='remuneracao', tipo='taxa',
          pergunta='Qual a renda média do responsável pelo domicílio em {onde}?',
          pistas=['rico', 'ricos', 'pobre', 'pobres', 'poder aquisitivo', 'classe', 'nobre', 'nobres', 'dinheiro', 'poder de compra']),
        I('pct_20a59', 'População de 20 a 59 anos',
          ['20 a 59 anos', 'populacao em idade ativa', 'idade ativa', 'adultos', 'pessoas em idade de trabalhar'],
          _campo_bairro('pct_20a59', '%', 'censo', chave_cidade=('mapa', 'pct_20a59_cidade')),
          modelo='Em {onde}, {valor} das pessoas têm entre 20 e 59 anos ({ano}).|{valor} da população de {onde} está na faixa de 20 a 59 anos ({ano}).', proximo='populacao', tipo='taxa',
          pergunta='Quantos moradores de {onde} têm de 20 a 59 anos?', pistas=['jovens', 'idosos', 'idade', 'faixa etaria', 'envelhecido']),
        I('vinculos', 'Empregos formais',
          ['vinculos', 'vinculos de emprego', 'empregos', 'emprego', 'vagas', 'postos de trabalho', 'trabalhadores',
           'carteira assinada', 'quantos empregos', 'pessoas empregadas', 'mercado de trabalho'],
          _vinculos,
          modelo='Em {onde}, há {valor} empregos formais ({ano}).|{onde} concentra {valor} empregos formais ({ano}).', proximo='remuneracao', tipo='conta',
          pergunta='Quantos empregos formais há em {onde}?', pistas=['trabalho', 'trabalha', 'trabalham', 'emprega', 'empregados', 'funcionarios', 'desemprego'],
          nota_bairro='Por bairro, o emprego é contado no endereço de quem emprega, e o setor público pesa muito em bairros com órgãos de governo, como o Centro Histórico.'),
        I('remuneracao', 'Remuneração média dos vínculos',
          ['salario', 'salarios', 'salario medio', 'remuneracao media', 'remuneracao', 'ganho medio', 'ganham', 'pagam',
           'ganha', 'ganho', 'ganhos', 'quanto ganha', 'quanto ganha um trabalhador', 'quanto ganham as pessoas',
           'quanto as pessoas ganham', 'quanto pagam'],
          _remuneracao,
          modelo='Quem tem carteira assinada em {onde} ganha, em média, {valor} ({ano}).|A remuneração média dos empregos formais em {onde} é de {valor} ({ano}).', proximo='vinculos', tipo='taxa',
          pergunta='Quanto ganha, em média, quem tem carteira assinada em {onde}?', pistas=['paga', 'pagamento', 'remunera', 'ordenado', 'contracheque'],
          nota_bairro='No bairro, esse valor é uma estimativa feita a partir das atividades que existem ali, não a média medida dos salários.'),
    ]
    # Definições dos botões "i" das telas (static/info.js) que a Rê usa para explicar cada indicador.
    definicoes = {'empresas_setor': 'secoes', 'empregos_setor': 'vinculosSetor', 'salario_setor': 'remSetor', 'ocupacoes': 'ocupacoes',
                  'empresas_ativas': 'empresas', 'aberturas': 'aberturas', 'empresas_por_mil': 'empresasMil', 'idade_empresas': 'idadeMedia',
                  'populacao': 'pop', 'domicilios': 'dom', 'renda_media': 'renda', 'pct_20a59': 'bairroIdade', 'vinculos': 'vinculos',
                  'remuneracao': 'remMediaCidade'}
    for ind in lista:
        ind.definicao = definicoes.get(ind.id, '')
        if ind.id == 'remuneracao':
            ind.definicao_bairro = 'remMedia'
    return lista


def _definicoes():
    from django.contrib.staticfiles import finders
    caminho = finders.find('info.js')
    defs = carregar_definicoes(caminho) if caminho else {}
    if not defs:
        log.warning('definições de static/info.js não lidas; a Rê não vai explicar indicadores')
    return defs


def _com_cache(ind):
    original = ind.consulta

    def consulta(p):
        chave = 'assistente:' + hashlib.md5(f'{_versao()}|{ind.id}|{p.bairro}|{p.ano}'.encode()).hexdigest()   # sem acento nem espaço
        achado = cache.get(chave)
        if achado is not None:
            return achado[0]
        dado = original(p)
        cache.set(chave, (dado,), 3600)    # a tupla permite guardar "sem informação" (None)
        return dado
    ind.consulta = consulta
    return ind


# --------------------------------------------------------------------------- instância

_lock = threading.Lock()
_atual = {'versao': None, 'roteador': None}


def _construir(com_claude=True):
    claude = None
    if com_claude and os.environ.get('ANTHROPIC_API_KEY'):
        claude = ClaudeAPI(os.environ.get('INVESTPOA_MODELO_CLAUDE', 'claude-sonnet-5-5'))
    url = os.environ.get('INVESTPOA_MODELO_ABERTO_URL')
    aberto = ModeloAbertoHTTP(url=url, modelo=os.environ.get('INVESTPOA_MODELO_ABERTO', 'qwen2.5:7b'),
                              api_key=os.environ.get('INVESTPOA_MODELO_ABERTO_KEY')) if url else None
    return Roteador([_com_cache(i) for i in indicadores()],
                    list(m.Bairro.objects.values_list('nome', flat=True)),
                    aberto, claude, CotaBanco(), registrar_uso,
                    setores=dict(m.Secao.objects.values_list('letra', 'nome')) or None, definicoes=_definicoes())


def obter_roteador():
    """Reconstrói quando os dados são recarregados (a lista de bairros vem do banco)."""
    versao = _versao()
    with _lock:
        if _atual['versao'] != versao or _atual['roteador'] is None:
            try:
                _atual['roteador'] = _construir()
            except ImportError:
                log.error('pacote anthropic não instalado; camada 3 desligada')
                _atual['roteador'] = _construir(com_claude=False)
            _atual['versao'] = versao
        return _atual['roteador']
