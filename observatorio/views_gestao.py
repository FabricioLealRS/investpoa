"""Gestão do InvestPOA (só is_staff): visão geral, uso do site, uso da Rê, usuários, boletim e atualização dos dados.
Tudo agregado: a medição de uso não guarda IP nem identifica visitante (ver observatorio/medicao.py)."""
import hashlib
import hmac
import secrets
import sys
import time
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import models as m
from . import tarefas
from .identidade import PRODUTO
from .medicao import PAGINAS

gestor = lambda f: login_required(user_passes_test(lambda u: u.is_active and u.is_staff, login_url=None)(f))
CAMADAS = {0: 'Sem resposta', 1: 'Consulta aos indicadores', 2: 'Explicação (modelo aberto)', 3: 'Análise (Claude)'}


def _periodo(request):
    try:
        d = int(request.GET.get('d', 30))
    except ValueError:
        d = 30
    d = d if d in (7, 30, 90) else 30
    hoje = timezone.localdate()
    return d, hoje - timedelta(days=d - 1), hoje


def _serie(linhas, ini, fim, campo):
    """Valor por dia de ini a fim, com zero nos dias sem registro (aqui zero é 'nenhuma visita', que é um fato medido)."""
    por_dia = {l['dia']: l[campo] for l in linhas}
    dias = [ini + timedelta(days=i) for i in range((fim - ini).days + 1)]
    return [f'{d:%d/%m}' for d in dias], [por_dia.get(d, 0) for d in dias]


def _nomes(tipo, valores):
    if tipo == 'bairro':
        return dict(m.Bairro.objects.filter(codigo__in=valores).values_list('codigo', 'nome'))
    if tipo == 'atividade':
        return dict(m.Atividade.objects.filter(codigo__in=valores).values_list('codigo', 'descricao'))
    return {}


def _pagina(request, nome, secao, **ctx):
    return render(request, f'gestao/{nome}.html', {'secao': secao, 'mensagens_novas': m.MensagemContato.objects.filter(lida=False).count(), **ctx})


@gestor
def painel(request):
    hoje = timezone.localdate()
    ini30 = hoje - timedelta(days=29)
    total = m.AcessoDia.objects.filter(pagina='*')
    def soma(desde, campo):
        return total.filter(dia__gte=desde).aggregate(s=Sum(campo))['s'] or 0
    rotulos, visitantes = _serie(total.filter(dia__gte=ini30).values('dia', 'unicos'), ini30, hoje, 'unicos')
    usuarios = get_user_model().objects
    re7 = m.UsoAssistente.objects.filter(dia__gte=hoje - timedelta(days=6)).exclude(motivo='reserva')
    sem_resposta = re7.filter(camada=0).count()
    envio = m.BoletimEnvio.objects.first()
    avisos = []
    edicoes = list(m.EdicaoDados.objects.all())
    ultima_execucao = {e.fonte: e for e in reversed(list(m.ExecucaoDados.objects.all()[:60]))}
    for f, e in ultima_execucao.items():
        if e.status == 'erro':
            avisos.append(f'A última atualização de {tarefas.FONTES[f][0]} deu erro: {e.resumo}')
    if not total.exists():
        avisos.append('Ainda não há visitas medidas: os números de uso começam a aparecer a partir do próximo acesso.')
    return _pagina(request, 'painel', 'painel', avisos=avisos, kpis=[
        ('Visitantes hoje', soma(hoje, 'unicos'), 'distintos'), ('Visitantes em 7 dias', soma(hoje - timedelta(days=6), 'unicos'), 'soma dos dias'),
        ('Visitantes em 30 dias', soma(ini30, 'unicos'), 'soma dos dias'), ('Visitas em 30 dias', soma(ini30, 'visitas'), 'páginas abertas'),
        ('Contas criadas', usuarios.filter(is_staff=False).count(), f'{usuarios.filter(is_staff=False, date_joined__gte=timezone.now() - timedelta(days=7)).count()} nos últimos 7 dias'),
        (f'Perguntas à {PRODUTO["assistente"]} (7 dias)', re7.count(), f'{sem_resposta} sem resposta')],
        grafico={'rotulos': rotulos, 'valores': visitantes}, edicoes=edicoes, envio=envio,
        execucoes=m.ExecucaoDados.objects.all()[:5])


@gestor
def uso(request):
    d, ini, fim = _periodo(request)
    linhas = m.AcessoDia.objects.filter(dia__gte=ini, dia__lte=fim)
    tot = linhas.filter(pagina='*')
    rotulos, unicos = _serie(tot.values('dia', 'unicos'), ini, fim, 'unicos')
    _, visitas = _serie(tot.values('dia', 'visitas'), ini, fim, 'visitas')
    resumo = tot.aggregate(v=Sum('visitas'), u=Sum('unicos'), mv=Sum('moveis'))
    paginas = [{'nome': PAGINAS.get('' if p['pagina'] == 'inicio' else p['pagina'], p['pagina']), 'visitas': p['v'], 'unicos': p['u'],
                'movel': round(100 * p['mv'] / p['v']) if p['v'] else None}
               for p in linhas.exclude(pagina='*').values('pagina').annotate(v=Sum('visitas'), u=Sum('unicos'), mv=Sum('moveis')).order_by('-v')]
    eventos = {}
    for tipo, rotulo in m.EventoDia.TIPOS:
        top = list(m.EventoDia.objects.filter(tipo=tipo, dia__gte=ini, dia__lte=fim).values('valor').annotate(n=Sum('n')).order_by('-n')[:10])
        nomes = _nomes(tipo, [t['valor'] for t in top])
        eventos[rotulo] = [{'nome': nomes.get(t['valor'], t['valor']), 'codigo': t['valor'], 'n': t['n']} for t in top]
    return _pagina(request, 'uso', 'uso', d=d, resumo=resumo, paginas=paginas, eventos=eventos,
                   grafico={'rotulos': rotulos, 'unicos': unicos, 'visitas': visitas},
                   pct_movel=round(100 * (resumo['mv'] or 0) / resumo['v']) if resumo['v'] else None)


@gestor
def re(request):
    d, ini, fim = _periodo(request)
    q = m.UsoAssistente.objects.filter(dia__gte=ini, dia__lte=fim).exclude(motivo='reserva')
    camadas = {c: {'nome': n, 'valores': []} for c, n in CAMADAS.items()}
    dias = [ini + timedelta(days=i) for i in range((fim - ini).days + 1)]
    cont = {(l['dia'], l['camada']): l['n'] for l in q.values('dia', 'camada').annotate(n=Count('id'))}
    for c in camadas:
        camadas[c]['valores'] = [cont.get((x, c), 0) for x in dias]
    por_camada = [{'nome': n, 'n': q.filter(camada=c).count()} for c, n in CAMADAS.items()]
    sem = list(q.filter(camada=0).exclude(motivo='').values('motivo').annotate(n=Count('id')).order_by('-n')[:10])
    nomes = {f'u{u.pk}': u.first_name or u.email or u.username for u in get_user_model().objects.filter(is_staff=False)}
    ranking = [{'nome': nomes.get(r['usuario'], r['usuario']), 'n': r['n']}
               for r in q.exclude(usuario='').values('usuario').annotate(n=Count('id')).order_by('-n')[:10]]
    soma = q.aggregate(ti=Sum('tokens_in'), to=Sum('tokens_out'))
    return _pagina(request, 're', 're', d=d, total=q.count(), anonimas=q.filter(usuario='').count(), por_camada=por_camada,
                   sem_resposta=sem, ranking=ranking, tokens=soma,
                   grafico={'rotulos': [f'{x:%d/%m}' for x in dias], 'series': [{'nome': c['nome'], 'valores': c['valores']} for c in camadas.values()]})


@gestor
def usuarios(request):
    Usuario = get_user_model()
    busca = request.GET.get('q', '').strip()
    base = Usuario.objects.select_related('perfil').order_by('-date_joined')
    if busca:
        base = base.filter(Q(email__icontains=busca) | Q(first_name__icontains=busca) | Q(username__icontains=busca))
    uso_re = dict(m.UsoAssistente.objects.exclude(motivo='reserva').exclude(usuario='').values_list('usuario').annotate(n=Count('id')))
    lista = []
    for u in base[:500]:
        p = getattr(u, 'perfil', None)
        lista.append({'u': u, 'perfil': p, 're': uso_re.get(f'u{u.pk}', 0)})
    conta = Usuario.objects.filter(is_staff=False)
    perfis = m.PerfilUsuario.objects
    return _pagina(request, 'usuarios', 'usuarios', lista=lista, busca=busca, resumo=[
        ('Contas', conta.count()), ('Ativas', conta.filter(is_active=True).count()), ('Entraram nos últimos 30 dias', conta.filter(last_login__gte=timezone.now() - timedelta(days=30)).count()),
        ('Querem o boletim', perfis.filter(boletim_conjuntura=True, usuario__is_active=True).count()),
        ('Aceitam novidades', perfis.filter(comunicacoes=True).count()), ('Aceitam divulgação', perfis.filter(email_marketing=True).count()),
        ('Equipe de gestão', Usuario.objects.filter(is_staff=True).count())])


@gestor
@require_POST
def usuario_criar(request):
    """Conta de acesso às camadas 2 e 3 da Rê (não entra na gestão: is_staff fica falso). O e-mail é o usuário."""
    Usuario = get_user_model()
    email = request.POST.get('email', '').strip().lower()
    senha = request.POST.get('password', '')
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, 'Informe um e-mail válido.')
        return redirect('gestao_usuarios')
    if Usuario.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
        messages.error(request, 'Já existe uma conta com esse e-mail.')
        return redirect('gestao_usuarios')
    try:
        validate_password(senha, Usuario(username=email, email=email))
    except ValidationError as erro:
        messages.error(request, 'Senha recusada: ' + ' '.join(erro.messages))
        return redirect('gestao_usuarios')
    Usuario.objects.create_user(username=email, email=email, password=senha, first_name=request.POST.get('nome', '').strip()[:150])
    messages.success(request, f'Conta {email} criada.')
    return redirect('gestao_usuarios')


@gestor
@require_POST
def usuario_alternar(request, pk):
    usuario = get_object_or_404(get_user_model(), pk=pk, is_staff=False)
    usuario.is_active = not usuario.is_active
    usuario.save(update_fields=['is_active'])
    messages.success(request, f'{usuario.email or usuario.username}: {"ativa" if usuario.is_active else "desativada"}.')
    return redirect('gestao_usuarios')


@gestor
def boletim(request):
    from . import boletim as bol
    from . import envio
    publicadas = {e.mes: e for e in m.EdicaoBoletim.objects.all()}
    enviadas = {x.chave.removeprefix('mes:'): x for x in m.BoletimEnvio.objects.filter(chave__startswith='mes:', concluido_em__isnull=False)}
    try:
        disponiveis = bol.meses_disponiveis()
        erro = '' if disponiveis else f'Ainda não há mês completo de {bol.extenso(bol.INICIO)} em diante.'
    except Exception as e:
        disponiveis, erro = [], f'Os dados ainda não foram carregados ({type(e).__name__}).'
    def linha(mes):
        return {'mes': mes, 'nome': bol.extenso(mes).capitalize(), 'pub': publicadas.get(mes), 'envio': enviadas.get(mes)}
    para_publicar = [linha(x) for x in reversed(disponiveis) if x not in publicadas]
    publicados = [linha(x) for x in sorted(publicadas, reverse=True)]
    return _pagina(request, 'boletim', 'boletim', para_publicar=para_publicar, publicados=publicados, erro=erro,
                   envios=m.BoletimEnvio.objects.all()[:12], destinatarios=len(bol.destinatarios()), configurado=envio.configurado())


@gestor
def boletim_previa(request, mes):
    """Como a edição ficará para quem a abrir: monta com os dados de agora, sem publicar nada."""
    from . import boletim as bol
    try:
        b = bol.montar(mes)
    except RuntimeError as e:
        messages.error(request, str(e))
        return redirect('gestao_boletim')
    ctx = bol.contexto(b.conteudo(), bol.bairros_do(request.user))
    ctx.update(edicao=mes, previa=True)
    return render(request, 'observatorio/boletim_edicao.html', ctx)


@gestor
@require_POST
def boletim_publicar(request, mes):
    from . import boletim as bol
    try:
        b = bol.montar(mes)
    except RuntimeError as e:
        messages.error(request, str(e))
        return redirect('gestao_boletim')
    m.EdicaoBoletim.objects.update_or_create(mes=mes, defaults={'conteudo': bol.conteudo_publicavel(b)})
    messages.success(request, f'Boletim de {bol.extenso(mes)} publicado. Ele se atualiza sozinho quando os dados do mês mudarem; nenhum e-mail é enviado por isso.')
    return redirect('gestao_boletim')


@gestor
@require_POST
def boletim_teste(request, mes):
    """Manda a edição publicada só para o e-mail de quem está na gestão, para conferir como chega."""
    from . import boletim as bol
    from . import envio
    edicao = m.EdicaoBoletim.objects.filter(mes=mes).first()
    try:
        b = bol.Boletim.de_edicao(edicao) if edicao else bol.montar(mes)   # mês ainda não publicado: o teste usa a prévia
    except RuntimeError as e:
        messages.error(request, str(e))
        return redirect('gestao_boletim')
    if not request.user.email:
        messages.error(request, 'Sua conta de gestão não tem e-mail.')
    elif not envio.configurado():
        messages.error(request, 'O envio de e-mail ainda não está configurado no servidor.')
    else:
        try:
            bol.enviar_um(b, request.user, email=request.user.email)
            messages.success(request, f'Teste de {bol.extenso(mes)} enviado para {request.user.email}. Nada foi registrado como envio.')
        except Exception as e:
            messages.error(request, f'Não foi possível enviar o teste: {type(e).__name__}.')
    return redirect('gestao_boletim')


@gestor
@require_POST
def boletim_enviar(request, mes):
    """Envia a edição publicada a todos que têm o boletim marcado. Cada mês só uma vez."""
    from . import boletim as bol
    from . import envio
    if not m.EdicaoBoletim.objects.filter(mes=mes).exists():
        messages.error(request, 'Publique o mês antes de enviar.')
    elif not envio.configurado():
        messages.error(request, 'O envio de e-mail ainda não está configurado no servidor.')
    elif m.BoletimEnvio.objects.filter(chave=f'mes:{mes}').exists():
        messages.error(request, f'O boletim de {bol.extenso(mes)} já foi enviado: cada mês só sai uma vez.')
    else:
        tarefas.enviar_boletim_edicao.delay(mes)
        messages.success(request, f'Envio do boletim de {bol.extenso(mes)} iniciado. O andamento aparece em "Envios por e-mail".')
    return redirect('gestao_boletim')


@gestor
@require_POST
def boletim_excluir(request, mes):
    from . import boletim as bol
    apagadas, _ = m.EdicaoBoletim.objects.filter(mes=mes).delete()
    messages.success(request, f'Boletim de {bol.extenso(mes)} excluído do site.') if apagadas else messages.error(request, 'Essa edição não está publicada.')
    return redirect('gestao_boletim')


def _quem_quer_novidades():
    """Quem aceitou receber as Novidades do InvestPOA: contas ativas com a opção marcada no perfil e inscrições antigas (sem conta) já confirmadas.
    Um endereço aparece uma vez só (a conta vale mais que a inscrição antiga). Ordem: quem entrou por último primeiro."""
    linhas = {}
    perfis = m.PerfilUsuario.objects.filter(comunicacoes=True, usuario__is_active=True).exclude(usuario__email='').select_related('usuario')
    for p in perfis:
        email = p.usuario.email.lower()
        linhas[email] = {'nome': p.usuario.first_name, 'email': email, 'origem': 'Conta', 'desde': p.atualizado_em,
                         'boletim': p.boletim_conjuntura, 'divulgacao': p.email_marketing}
    for i in m.InscricaoBoletim.objects.filter(confirmada_em__isnull=False):
        linhas.setdefault(i.email.lower(), {'nome': '', 'email': i.email.lower(), 'origem': 'Formulário antigo (sem conta)', 'desde': i.confirmada_em,
                                            'boletim': False, 'divulgacao': False})
    return sorted(linhas.values(), key=lambda x: x['desde'], reverse=True)


def _celula_csv(v):
    v = str(v or '')
    return "'" + v if v[:1] in ('=', '+', '-', '@', '\t', '\r') else v   # texto que o usuário digitou não vira fórmula na planilha


@gestor
def novidades(request):
    """Lista de quem quer receber as Novidades do InvestPOA; com ?csv=1 baixa nome, e-mail e origem."""
    lista = _quem_quer_novidades()
    if request.GET.get('csv') == '1':
        import csv

        from django.http import HttpResponse
        resp = HttpResponse(content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = 'attachment; filename="novidades-investpoa.csv"'
        resp.write('\ufeff')
        w = csv.writer(resp, delimiter=';')
        w.writerow(['Nome', 'E-mail', 'Origem', 'Desde'])
        for x in lista:
            w.writerow([_celula_csv(x['nome']), _celula_csv(x['email']), x['origem'], timezone.localtime(x['desde']).strftime('%d/%m/%Y')])
        return resp
    return _pagina(request, 'novidades', 'novidades', lista=lista, contas=sum(1 for x in lista if x['origem'] == 'Conta'),
                   antigos=sum(1 for x in lista if x['origem'] != 'Conta'))


@gestor
def mensagens(request):
    """Mensagens do formulário de contato e para onde elas são encaminhadas."""
    cfg = m.ConfigContato.obter()
    return _pagina(request, 'mensagens', 'mensagens', lista=m.MensagemContato.objects.all()[:200], total=m.MensagemContato.objects.count(),
                   config=cfg, destinos_atuais=cfg.lista(), padrao=settings.CONTATO_DESTINO, usa_padrao=not (cfg.destinos or '').strip())


@gestor
@require_POST
def mensagens_config(request):
    cfg = m.ConfigContato.obter()
    brutos = [x.strip().lower() for linha in request.POST.get('destinos', '').splitlines() for x in linha.split(',')]
    enderecos = list(dict.fromkeys(x for x in brutos if x))
    for e in enderecos:
        try:
            validate_email(e)
        except ValidationError:
            messages.error(request, f'"{e}" não é um e-mail válido. Nada foi alterado.')
            return redirect('gestao_mensagens')
    cfg.destinos = '\n'.join(enderecos)
    cfg.save()
    messages.success(request, 'As mensagens passam a ir para: ' + ', '.join(cfg.lista()) + '.')
    return redirect('gestao_mensagens')


@gestor
@require_POST
def mensagem_lida(request, pk):
    msg = get_object_or_404(m.MensagemContato, pk=pk)
    msg.lida = not msg.lida
    msg.save(update_fields=['lida'])
    return redirect('gestao_mensagens')


@gestor
@require_POST
def mensagem_excluir(request, pk):
    get_object_or_404(m.MensagemContato, pk=pk).delete()
    messages.success(request, 'Mensagem excluída.')
    return redirect('gestao_mensagens')


@gestor
def dados(request):
    cfg = m.ConfigAtualizacao.obter()
    ultimas = {}
    for e in m.ExecucaoDados.objects.all()[:100]:
        ultimas.setdefault(e.fonte, e)
    edicoes = {e.fonte: e for e in m.EdicaoDados.objects.all()}
    fontes = [{'chave': k, 'nome': n, 'desc': d, 'auto': getattr(cfg, f'auto_{k}'), 'ultima': ultimas.get(k),
               'edicao': edicoes.get(k)} for k, (n, d) in tarefas.FONTES.items()]
    contagens = [('Bairros', m.Bairro.objects.count()), ('Atividades (CNAE)', m.Atividade.objects.count()),
                 ('Empresas por bairro e atividade', m.EmpresasBairroAtividade.objects.count()), ('Série anual por bairro', m.SerieEmpresasAno.objects.count()),
                 ('Emprego por bairro', m.EmpregoBairro.objects.count()), ('Meses do CAGED', m.MovimentoCaged.objects.count())]
    return _pagina(request, 'dados', 'dados', fontes=fontes, historico=m.ExecucaoDados.objects.all()[:25], contagens=contagens,
                   outras_edicoes=[e for k, e in edicoes.items() if k not in tarefas.FONTES])


@gestor
@require_POST
def atualizar_agora(request, fonte):
    if fonte not in tarefas.FONTES:
        return redirect('gestao_dados')
    reprocessar = fonte in tarefas.REPROCESSAVEIS and request.POST.get('reprocessar') == '1'
    e = tarefas.enfileirar(fonte, request.user.email or request.user.username, reprocessar=reprocessar)
    messages.success(request, f'{"Reprocessamento" if reprocessar else "Atualização"} de {tarefas.FONTES[fonte][0]} pedido; o andamento aparece abaixo.') if e else \
        messages.error(request, f'{tarefas.FONTES[fonte][0]} já está na fila ou rodando.')
    return redirect('gestao_dados')


@gestor
@require_POST
def cancelar_execucao(request, pk):
    e = get_object_or_404(m.ExecucaoDados, pk=pk)
    r = tarefas.cancelar(e, request.user.email or request.user.username)
    if r is None:
        messages.error(request, 'Essa execução já terminou: não há o que cancelar.')
    else:
        messages.success(request, f'{tarefas.FONTES.get(e.fonte, (e.fonte,))[0]} cancelado. {r[0]} arquivo(s) incompleto(s) apagado(s). Já dá para chamar de novo.')
    return redirect('gestao_dados')


@gestor
@require_POST
def limpar_incompletos(request, fonte):
    if fonte in tarefas.FONTES:
        n, total = tarefas.limpar_incompletos(fonte)
        messages.success(request, f'{n} arquivo(s) incompleto(s) de {tarefas.FONTES[fonte][0]} apagado(s) ({total / 1024 ** 2:.0f} MB).' if n else 'Nenhum arquivo incompleto.')
    return redirect('gestao_dados')


@gestor
@require_POST
def automatico(request, fonte):
    if fonte in tarefas.FONTES:
        cfg = m.ConfigAtualizacao.obter()
        setattr(cfg, f'auto_{fonte}', request.POST.get('ligado') == '1')
        cfg.save()
        messages.success(request, f'Atualização automática de {tarefas.FONTES[fonte][0]} {"ligada" if getattr(cfg, f"auto_{fonte}") else "desligada"}.')
    return redirect('gestao_dados')


@gestor
def execucao(request, pk):
    return _pagina(request, 'execucao', 'dados', e=(e := get_object_or_404(m.ExecucaoDados, pk=pk)), fonte_nome=tarefas.FONTES.get(e.fonte, (e.fonte,))[0])


# ---- Minha conta: troca de e-mail do gestor, com código enviado ao e-mail ANTIGO --------------------------------------------------------

CHAVE_TROCA = 'gestao_troca_email'
VALIDADE_CODIGO = 600   # 10 minutos
MAX_TENTATIVAS = 5


def _hash_codigo(codigo):
    return hmac.new(settings.SECRET_KEY.encode(), codigo.encode(), hashlib.sha256).hexdigest()


def _enviar_codigo(antigo, nome, novo, codigo):
    from . import emails, envio
    html, texto = emails.montar(
        'Troca de e-mail da gestão',
        [f'Pedimos para trocar o e-mail da sua conta de gestão para <b>{novo}</b>. Digite o código abaixo na tela "Minha conta" para confirmar. '
         'Ele vale por <b>10 minutos</b>.'],
        saudacao=f'Olá, {nome}.' if nome and nome != antigo else 'Olá.', codigo=codigo, etiqueta='INVESTPOA · GESTÃO',
        nota='Se não foi você, ignore esta mensagem e troque a sua senha: sem o código, nada muda.')
    if not envio.configurado():
        if settings.DEBUG:
            print(f'[desenvolvimento] código de troca de e-mail: {codigo}', file=sys.stderr)
            return True
        return False
    envio.enviar(antigo, nome, 'Código para trocar o e-mail da gestão do InvestPOA', html, texto, tags=['gestao-troca-email'])
    return True


@gestor
def conta(request):
    pendente = request.session.get(CHAVE_TROCA)
    if pendente and pendente['exp'] < time.time():
        request.session.pop(CHAVE_TROCA, None)
        pendente = None
    return _pagina(request, 'conta', 'conta', pendente=pendente, antigo=request.user.email)


@gestor
@require_POST
def conta_pedir_codigo(request):
    Usuario = get_user_model()
    antigo, novo = request.user.email, request.POST.get('novo', '').strip().lower()
    if not antigo:
        messages.error(request, 'Esta conta não tem e-mail cadastrado, então não há para onde enviar o código. Defina o e-mail pelo servidor (manage.py changepassword/shell).')
        return redirect('gestao_conta')
    try:
        validate_email(novo)
    except ValidationError:
        messages.error(request, 'Informe um e-mail válido.')
        return redirect('gestao_conta')
    if novo == antigo.lower():
        messages.error(request, 'Esse já é o e-mail da conta.')
        return redirect('gestao_conta')
    if Usuario.objects.filter(Q(email__iexact=novo) | Q(username__iexact=novo)).exclude(pk=request.user.pk).exists():
        messages.error(request, 'Já existe outra conta com esse e-mail.')
        return redirect('gestao_conta')
    anterior = request.session.get(CHAVE_TROCA)
    if anterior and anterior['exp'] - VALIDADE_CODIGO > time.time() - 60:
        messages.error(request, 'Um código foi enviado há menos de 1 minuto. Aguarde para pedir outro.')
        return redirect('gestao_conta')
    codigo = f'{secrets.randbelow(10 ** 6):06d}'
    try:
        enviado = _enviar_codigo(antigo, request.user.first_name or antigo, novo, codigo)
    except Exception:
        enviado = False
    if not enviado:
        messages.error(request, 'Não foi possível enviar o código agora. Confira a configuração de e-mail do servidor e tente de novo.')
        return redirect('gestao_conta')
    request.session[CHAVE_TROCA] = {'novo': novo, 'hash': _hash_codigo(codigo), 'exp': time.time() + VALIDADE_CODIGO, 'tent': 0}
    messages.success(request, f'Enviamos um código de 6 dígitos para {antigo}. Digite-o abaixo para confirmar a troca para {novo}.')
    return redirect('gestao_conta')


@gestor
@require_POST
def conta_confirmar(request):
    pendente = request.session.get(CHAVE_TROCA)
    if not pendente or pendente['exp'] < time.time():
        request.session.pop(CHAVE_TROCA, None)
        messages.error(request, 'O código expirou. Peça um novo.')
        return redirect('gestao_conta')
    pendente['tent'] += 1
    if pendente['tent'] > MAX_TENTATIVAS:
        request.session.pop(CHAVE_TROCA, None)
        messages.error(request, 'Muitas tentativas erradas. Peça um novo código.')
        return redirect('gestao_conta')
    request.session[CHAVE_TROCA] = pendente
    if not hmac.compare_digest(_hash_codigo(request.POST.get('codigo', '').strip()), pendente['hash']):
        messages.error(request, f'Código incorreto. Restam {MAX_TENTATIVAS - pendente["tent"]} tentativa(s).')
        return redirect('gestao_conta')
    Usuario = get_user_model()
    novo, antigo = pendente['novo'], request.user.email
    if Usuario.objects.filter(Q(email__iexact=novo) | Q(username__iexact=novo)).exclude(pk=request.user.pk).exists():
        request.session.pop(CHAVE_TROCA, None)
        messages.error(request, 'Esse e-mail passou a pertencer a outra conta. Escolha outro.')
        return redirect('gestao_conta')
    u = request.user
    if u.username.lower() == antigo.lower():   # usuário igual ao e-mail antigo: acompanha a troca
        u.username = novo
    u.email = novo
    u.save(update_fields=['email', 'username'])
    request.session.pop(CHAVE_TROCA, None)
    try:   # aviso ao endereço antigo de que a troca foi feita
        from . import emails, envio
        if envio.configurado():
            html, texto = emails.montar('E-mail da gestão trocado', [f'O e-mail da sua conta de gestão foi trocado para <b>{novo}</b>.'],
                                        saudacao=f'Olá, {u.first_name}.' if u.first_name else 'Olá.', etiqueta='INVESTPOA · GESTÃO',
                                        nota='Se não foi você, troque a senha agora e avise a equipe.')
            envio.enviar(antigo, u.first_name or antigo, 'O e-mail da sua conta de gestão do InvestPOA foi trocado', html, texto, tags=['gestao-troca-email'])
    except Exception:
        pass
    messages.success(request, f'E-mail trocado para {novo}. A partir de agora entre com ele.')
    return redirect('gestao_conta')
