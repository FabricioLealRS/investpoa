import logging
from datetime import timedelta
from html import escape
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods, require_safe

from . import models as m
from .forms import CadastroForm, ContatoForm, InscricaoBoletimForm, PerfilForm
from . import indicadores_iss, payloads, seguranca

log = logging.getLogger(__name__)


@require_safe
def inicio(request):
    return _inicio(request)


def _inicio(request, *, form_boletim=None, form_contato=None, status=200):
    return render(request, 'observatorio/index.html', {
        'form_boletim': form_boletim if form_boletim is not None else InscricaoBoletimForm(prefix='boletim'),
        'form_contato': form_contato if form_contato is not None else ContatoForm(prefix='contato'),
    }, status=status)


@require_POST
def boletim_inscrever(request):
    from . import boletim

    form = InscricaoBoletimForm(request.POST, prefix='boletim')
    if not form.is_valid():
        return _inicio(request, form_boletim=form, status=422)
    if not seguranca.permitir_formulario(request, 'boletim', 10):
        form.add_error(None, 'Muitas solicitações em pouco tempo. Tente novamente em alguns minutos.')
        return _inicio(request, form_boletim=form, status=429)

    inscricao, _ = m.InscricaoBoletim.objects.get_or_create(email=form.cleaned_data['email'])
    agora = timezone.now()
    pendente = m.InscricaoBoletim.objects.filter(pk=inscricao.pk, confirmada_em__isnull=True)
    reservar = pendente.filter(Q(solicitada_em__isnull=True) | Q(solicitada_em__lt=agora - timedelta(minutes=2)))
    if reservar.update(solicitada_em=agora):
        try:
            boletim.enviar_confirmacao(inscricao)
        except Exception as erro:
            pendente.filter(solicitada_em=agora).update(solicitada_em=inscricao.solicitada_em)
            log.warning('Falha ao enviar confirmação de boletim: %s', type(erro).__name__)
            form.add_error(None, 'Não foi possível enviar a confirmação agora. Tente novamente mais tarde.')
            return _inicio(request, form_boletim=form, status=503)
    messages.success(request, 'Se o endereço ainda não estiver inscrito, confira seu e-mail para confirmar a inscrição.',
                     extra_tags='boletim')
    return redirect(reverse('inicio') + '#novidades')


@require_POST
def contato(request):
    from . import envio

    form = ContatoForm(request.POST, prefix='contato')
    if not form.is_valid():
        return _inicio(request, form_contato=form, status=422)
    if not seguranca.permitir_formulario(request, 'contato', 5):
        form.add_error(None, 'Muitas mensagens em pouco tempo. Tente novamente em alguns minutos.')
        return _inicio(request, form_contato=form, status=429)

    nome, email, mensagem = (form.cleaned_data[campo] for campo in ('nome', 'email', 'mensagem'))
    texto = f'Mensagem enviada pelo site InvestPOA.\n\nNome: {nome}\nE-mail: {email}\n\n{mensagem}'
    html = '<p>' + escape(texto).replace('\n', '<br>') + '</p>'
    try:
        envio.enviar(settings.CONTATO_DESTINO, 'InvestPOA', 'Mensagem pelo site InvestPOA', html, texto,
                     tags=['contato-site'], reply_to=email)
    except Exception as erro:
        log.warning('Falha no envio de contato: %s', type(erro).__name__)
        form.add_error(None, 'Não foi possível enviar sua mensagem agora. Tente novamente em alguns minutos.')
        return _inicio(request, form_contato=form, status=503)
    messages.success(request, 'Mensagem enviada! A equipe responde no e-mail que você informou.', extra_tags='contato')
    return redirect(reverse('inicio') + '#contato')


def pagina(nome):
    def view(request):
        contexto = {'iss': indicadores_iss.para_pagina(nome)} if nome in indicadores_iss.RECORTES else {}
        return render(request, f'observatorio/{nome}.html', contexto)
    return view


def telao(request):
    """Vitrine para telão (exibição contínua). O QR code usa o segno, se instalado; sem ele só aparece o endereço."""
    from django.conf import settings
    from django.urls import reverse
    url = settings.URL_PUBLICA or request.build_absolute_uri(reverse('inicio'))
    resposta = render(request, 'observatorio/telao.html', {
        'qr_svg': _qr_svg(url),
        'url_exibida': url.split('://', 1)[-1].rstrip('/'),
        'iss': indicadores_iss.para_telao(),
    })
    # Só esta página pode ser exibida dentro de outra, e só pelas origens autorizadas (INVESTPOA_TELAO_EMBUTIR_EM).
    # Sem origens configuradas, nada muda: bloqueio total, como no resto do site.
    if settings.TELAO_EMBUTIR_EM:
        resposta.xframe_options_exempt = True
        resposta.embutir_em = ' '.join(settings.TELAO_EMBUTIR_EM)
    return resposta


def _qr_svg(url):
    from functools import lru_cache

    @lru_cache(maxsize=4)
    def gerar(u):
        try:
            import segno
        except ImportError:
            return ''
        return segno.make(u, error='m').svg_inline(omitsize=True, dark='#061033', light='#ffffff', border=2)
    return gerar(url)


def metodologia(request):
    from .extracao import classificacao
    edicoes = list(m.EdicaoDados.objects.all())
    tabelas = m.ResumoCidade.objects.filter(chave='cnpj_tabelas').first()
    descricoes = (tabelas.dados.get('motivos') or {}) if tabelas else {}
    motivos = [(cod, nome, classificacao.TIPOS_SAIDA[classificacao.tipo_saida('08', cod, descricoes)]) for cod, nome in sorted(descricoes.items())]
    return render(request, 'observatorio/metodologia.html', {'c': classificacao.metodologia(), 'edicoes': edicoes, 'motivos': motivos})


@require_GET
@cache_control(public=True, max_age=300)
def dados_js(request, arquivo):
    if arquivo not in payloads.CONSTRUTORES:
        raise Http404
    try:
        texto = payloads.js(arquivo)
    except m.ResumoCidade.DoesNotExist:
        raise Http404('Dados ainda não carregados (rode manage.py carregar_dados).')
    return HttpResponse(texto, content_type='application/javascript; charset=utf-8')


# API JSON somente leitura. Só agregados por bairro; "sem informação" é null.

def _bairro_resumo(b):
    return {'codigo': b.codigo, 'nome': b.nome, 'area_km2': b.area_km2, 'populacao': b.populacao,
            'domicilios': b.domicilios, 'renda_media': b.renda_media, 'pct_20a59': b.pct_20a59,
            'empresas_ativas': b.ativas, 'aberturas_12m': b.aberturas_12m,
            'outros_cnpjs_ativos': b.outros_cadastros,
            'empresas_por_mil_moradores': round(1000 * b.ativas / b.populacao, 1) if b.ativas is not None and b.populacao else None}


@require_GET
def api_bairros(request):
    return JsonResponse({'bairros': [_bairro_resumo(b) for b in m.Bairro.objects.all()]})


@require_GET
def api_bairro(request, codigo):
    try:
        b = m.Bairro.objects.get(codigo=codigo)
    except m.Bairro.DoesNotExist:
        raise Http404
    d = _bairro_resumo(b)
    d.update(portes=b.portes, secoes=b.secoes, atividades_mais_comuns=b.atividades_top,
             serie=[{'ano': s.ano, 'ativas': s.ativas, 'aberturas': s.aberturas, 'saidas': s.saidas,
                     'simples': s.simples, 'saidas_encerramento': s.saidas_encerramento, 'saidas_administrativas': s.saidas_administrativas}
                    for s in b.serie.all()],
             emprego=[{'ano': e.ano, 'vinculos': e.vinculos, 'estabelecimentos': e.estabelecimentos,
                       'remuneracao_media': e.remuneracao_media} for e in b.emprego.all()])
    return JsonResponse(d)


@require_GET
@cache_control(public=True, max_age=3600)
def api_pontos(request):
    """Pontos de referência da cidade, por categoria: [lat, lon, nome]. Nome vazio = sem informação."""
    from django.core.cache import cache
    from . import pontos as p
    dados = cache.get('pontos_json')
    if dados is None:
        por = {}
        for pt in m.PontoReferencia.objects.order_by('nome'):
            por.setdefault(pt.categoria, []).append([pt.lat, pt.lon, pt.nome])
        dados = {'categorias': [{'id': k, 'nome': v[0], 'cor': v[1], 'total': len(por.get(k, []))} for k, v in p.CATEGORIAS.items()],
                 'pontos': por, 'fonte': 'OpenStreetMap'}
        cache.set('pontos_json', dados, 86400)
    return JsonResponse(dados)


INDICADORES = {'populacao', 'domicilios', 'renda_media', 'pct_20a59', 'empresas_ativas', 'aberturas_12m',
               'empresas_por_mil_moradores'}


@require_GET
def api_ranking(request):
    ind = request.GET.get('indicador', 'empresas_ativas')
    if ind not in INDICADORES:
        return JsonResponse({'erro': 'indicador inválido', 'validos': sorted(INDICADORES)}, status=400)
    linhas = [_bairro_resumo(b) for b in m.Bairro.objects.all()]
    com = sorted((l for l in linhas if l[ind] is not None), key=lambda l: l[ind], reverse=True)
    sem = [l['nome'] for l in linhas if l[ind] is None]
    return JsonResponse({'indicador': ind, 'ranking': [{'codigo': l['codigo'], 'nome': l['nome'], 'valor': l[ind]} for l in com],
                         'sem_informacao': sem})


@require_GET
def api_comparar(request):
    codigos = [request.GET.get('a'), request.GET.get('b')]
    achados = {b.codigo: b for b in m.Bairro.objects.filter(codigo__in=[c for c in codigos if c])}
    if len(achados) != 2:
        return JsonResponse({'erro': 'informe a e b com códigos de bairros diferentes'}, status=400)
    return JsonResponse({'a': _bairro_resumo(achados[codigos[0]]), 'b': _bairro_resumo(achados[codigos[1]])})


@require_GET
def api_atividade(request, cnae):
    try:
        a = m.Atividade.objects.get(codigo=cnae)
    except m.Atividade.DoesNotExist:
        raise Http404
    mesma = {c: n for c, n in m.EmpresasBairroAtividade.objects.filter(atividade=a).values_list('bairro__codigo', 'ativas')}
    grupo = {}
    for cod, n in m.EmpresasBairroAtividade.objects.filter(atividade__codigo__startswith=a.codigo[:3]).exclude(
            atividade=a).values_list('bairro__codigo', 'ativas'):
        grupo[cod] = grupo.get(cod, 0) + n
    return JsonResponse({'codigo': a.codigo, 'descricao': a.descricao, 'grupo': a.codigo[:3],
                         'bairros': [{'codigo': b.codigo, 'nome': b.nome, 'mesma_atividade': mesma.get(b.codigo, 0),
                                      'parecidas': grupo.get(b.codigo, 0)} for b in m.Bairro.objects.all()]})


# Rê, a assistente (roteador de perguntas). Anônimo usa só a camada 1; as camadas 2 e 3 exigem login.

def _csrf_ok(request):
    from django.middleware.csrf import CsrfViewMiddleware
    return CsrfViewMiddleware(lambda r: None).process_view(request, None, (), {}) is None


def _ip(request):
    # O último valor de X-Forwarded-For é o que o Nginx acrescentou (o anterior pode ser forjado).
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return xff.split(',')[-1].strip() if xff else request.META.get('REMOTE_ADDR', '')


def _limite_ritmo(request, por_minuto=20):
    from django.core.cache import cache
    chave = f'assistente:ritmo:{_ip(request)}'
    cache.add(chave, 0, 60)
    try:
        return cache.incr(chave) <= por_minuto
    except ValueError:
        return True


@csrf_exempt
@require_POST
def api_assistente(request):
    import json
    from . import assistente
    logado = request.user.is_authenticated
    if logado and not _csrf_ok(request):
        return JsonResponse({'erro': 'CSRF inválido'}, status=403)
    if not _limite_ritmo(request):
        return JsonResponse({'erro': 'Muitas perguntas seguidas. Aguarde um minuto.'}, status=429)
    try:
        corpo = json.loads(request.body or b'{}')
        pergunta = corpo.get('pergunta', '')
    except (ValueError, AttributeError):
        return JsonResponse({'erro': 'envie JSON {"pergunta": "..."}'}, status=400)
    if not isinstance(pergunta, str):
        return JsonResponse({'erro': 'pergunta deve ser texto'}, status=400)
    # contexto (última resposta) e escolha (sugestão clicada) vêm do navegador: só textos curtos, o roteador confere cada valor.
    contexto, escolha = _curto(corpo.get('contexto')) or {}, _curto(corpo.get('escolha'))
    if isinstance(corpo.get('contexto'), dict) and _curto(corpo['contexto'].get('pendente')):
        contexto['pendente'] = _curto(corpo['contexto']['pendente'])
    r = assistente.obter_roteador().responder(pergunta, f'u{request.user.pk}' if logado else None, contexto, escolha)
    return JsonResponse({'texto': r.texto, 'camada': int(r.camada), 'fontes': r.fontes, 'exige_login': r.exige_login, 'conversa': r.conversa, 'dado': r.dado,
                         'corrigidas': [list(t) for t in r.corrigidas], 'sugestoes': r.sugestoes, 'contexto': r.contexto})


def _curto(d):
    """Só as chaves conhecidas, com texto curto; o resto é descartado."""
    if not isinstance(d, dict):
        return None
    return {k: d[k][:120] for k in ('indicador', 'bairro', 'setor', 'modo', 'ocupacao') if isinstance(d.get(k), str)} or None


def cadastrar(request):
    """Cadastro público de usuário (acesso à Rê). Não concede permissão de gestão."""
    if request.user.is_authenticated:
        return redirect('inicio')
    form = CadastroForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.save())
        return redirect('inicio')
    return render(request, 'observatorio/cadastrar.html', {'form': form})


SAL_EMAIL = 'troca-email'
VALIDADE_CHAVE = 600  # 10 minutos


def _enviar_chave_email(request, novo):
    """Manda ao novo endereço o link com a chave de confirmação (vale 10 minutos). Devolve (ok, mensagem)."""
    from django.conf import settings
    from django.core import signing
    from django.core.cache import cache
    from html import escape
    from . import envio
    if cache.get(f'troca-email-{request.user.pk}'):
        return False, 'Aguarde um minuto antes de pedir outra chave.'
    chave = signing.dumps({'u': request.user.pk, 'novo': novo, 'atual': (request.user.email or '').lower()}, salt=SAL_EMAIL)
    link = request.build_absolute_uri(reverse('confirmar_email', args=[chave]))
    from . import emails
    html, texto = emails.montar(
        'Confirme seu novo e-mail',
        ['Recebemos o pedido para trocar o e-mail da sua conta para este endereço. Para confirmar, use o botão abaixo. '
         'O link vale por <b>10 minutos</b> e só funciona com você conectado à sua conta.'],
        saudacao=f'Olá, {request.user.first_name}.' if request.user.first_name else 'Olá.', botao=('Confirmar novo e-mail', link),
        nota='Se não foi você, ignore esta mensagem: nada será alterado.')
    if not envio.configurado():
        if settings.DEBUG:
            import sys
            print(f'[desenvolvimento] link de confirmação de e-mail: {link}', file=sys.stderr)
            cache.set(f'troca-email-{request.user.pk}', 1, 60)
            return True, 'Modo de desenvolvimento: o link foi escrito no console do servidor.'
        return False, 'O envio de e-mail ainda não está configurado. Tente mais tarde.'
    try:
        envio.enviar(novo, request.user.first_name, 'Confirme seu novo e-mail no InvestPOA', html, texto, tags=['troca-email'])
    except Exception:
        return False, 'Não foi possível enviar o e-mail agora. Tente novamente em instantes.'
    cache.set(f'troca-email-{request.user.pk}', 1, 60)
    return True, ''


@login_required(login_url='entrar')
def perfil(request):
    """Perfil: nome, e-mail (troca com chave enviada ao novo endereço) e acordos de comunicação."""
    p, _ = m.PerfilUsuario.objects.get_or_create(usuario=request.user)
    form = PerfilForm(request.user, p, request.POST or None)
    salvo, pendente, aviso = False, None, ''
    if request.method == 'POST' and form.is_valid():
        novo = form.save()
        salvo = True
        if novo:
            ok, aviso = _enviar_chave_email(request, novo)
            pendente = novo if ok else None
            if not ok:
                form.add_error('email', aviso)
                aviso = ''
    from . import boletim_visual
    bairros = [{'nome': b.nome, 'forma': boletim_visual.forma(b.codigo, cor='#0027a2')} for b in p.bairros_boletim.order_by('nome')]
    return render(request, 'observatorio/perfil.html', {
        'form': form, 'salvo': salvo, 'perfil': p, 'bairros_perfil': bairros, 'pendente': pendente, 'aviso': aviso,
        'email_status': request.GET.get('email'),
        'inicial': (request.user.first_name or request.user.email or '?')[:1].upper()})


@login_required(login_url='entrar')
def confirmar_email(request, chave):
    """Aplica a troca de e-mail se a chave for válida (10 minutos), da própria pessoa e ainda coerente com a conta."""
    from django.contrib.auth import get_user_model
    from django.core import signing
    try:
        d = signing.loads(chave, salt=SAL_EMAIL, max_age=VALIDADE_CHAVE)
    except signing.SignatureExpired:
        return redirect(reverse('perfil') + '?email=expirou')
    except signing.BadSignature:
        return redirect(reverse('perfil') + '?email=invalido')
    u = request.user
    if d['u'] != u.pk or (u.email or '').lower() != d['atual']:
        return redirect(reverse('perfil') + '?email=invalido')
    U = get_user_model()
    if U.objects.filter(username__iexact=d['novo']).exclude(pk=u.pk).exists() or U.objects.filter(email__iexact=d['novo']).exclude(pk=u.pk).exists():
        return redirect(reverse('perfil') + '?email=ocupado')
    if u.username.lower() == d['atual']:  # contas do cadastro público entram pelo e-mail
        u.username = d['novo']
    u.email = d['novo']
    u.save()
    return redirect(reverse('perfil') + '?email=ok')


def _edicoes_boletim():
    """Edições liberadas pela gestão, a mais recente primeiro: (mês, conteúdo, edição)."""
    return [(e.mes, e.conteudo, e) for e in m.EdicaoBoletim.objects.all()]


def _edicao_boletim(ed):
    lista = _edicoes_boletim()
    achada = next((x for x in lista if x[0] == str(ed)), None)
    if achada is None:
        raise Http404
    return achada


def _rotulo_edicao(k, c, e):
    from . import boletim
    return boletim.extenso(c['ref_caged']).capitalize(), f'Publicado em {e.publicada_em:%d/%m/%Y}'


def boletins(request):
    """Apresentação pública e estante personalizada para quem entrou na conta."""
    from . import boletim, boletim_visual
    if not request.user.is_authenticated:
        exemplo = next(iter(_edicoes_boletim()), None)
        return render(request, 'observatorio/boletins.html', {
            'exemplo': exemplo[0] if exemplo else None,
            'mapa': boletim_visual.mapa(cor_base='#ffffff26', contorno='#ffffff33')})
    perfil_, _ = m.PerfilUsuario.objects.get_or_create(usuario=request.user)
    cards = []
    for k, c, e in _edicoes_boletim():
        mes, sub = _rotulo_edicao(k, c, e)
        cards.append({'id': k, 'mes': mes.split(' de ')[0], 'ano': mes.split(' de ')[1], 'sub': sub, 'previa': False})
    escolhidos = [{'codigo': b.codigo, 'nome': b.nome, 'forma': boletim_visual.forma(b.codigo, cor='#ffffff')}
                  for b in perfil_.bairros_boletim.order_by('nome')]
    marcados = {x['codigo'] for x in escolhidos}
    negocios = list(perfil_.negocios_boletim.order_by('pk').values('codigo', 'descricao'))
    return render(request, 'observatorio/boletins.html', {
        'cards': cards, 'escolhidos': escolhidos, 'negocios': negocios, 'negocios_salvos': request.GET.get('negocios'),
        'bairros': [(c, n) for c, n in m.Bairro.objects.order_by('nome').values_list('codigo', 'nome') if c not in marcados],
        'salvo': request.GET.get('salvo'), 'mapa': boletim_visual.mapa(cor_base='#ffffff26', contorno='#ffffff33')})


def boletim_ver(request, ed):
    """A edição na tela (capa, Porto Alegre, bairros). ?b=código escolhe outros bairros; ?imprimir=1 abre a impressão."""
    from . import boletim
    k, c, e = _edicao_boletim(ed)
    codigos = [x for x in request.GET.getlist('b') if x] if 'b' in request.GET else boletim.bairros_do(request.user)
    ctx = boletim.contexto(c, codigos)
    ctx.update(edicao=k, imprimir=bool(request.GET.get('imprimir')))
    return render(request, 'observatorio/boletim_edicao.html', ctx)


def _pdf_ou_impressao(request, template, ctx, nome, url_tela):
    """PDF de uma página do boletim. Sem o WeasyPrint instalado, abre a versão da tela já na janela de impressão."""
    from django.template.loader import render_to_string
    try:
        from weasyprint import HTML
    except (ImportError, OSError):
        return redirect(f"{url_tela}{'&' if '?' in url_tela else '?'}imprimir=1")
    html = render_to_string(template, ctx, request=request)
    base = 'http://pdf.local/'

    def buscar(url, *a, **kw):
        from urllib.parse import urlparse
        from weasyprint import default_url_fetcher
        if url.startswith(base + 'static/'):
            rel = urlparse(url).path[len('/static/'):]
            from django.conf import settings
            for pasta in (settings.BASE_DIR / 'static', getattr(settings, 'STATIC_ROOT', None)):
                if pasta and (Path(pasta) / rel).is_file():
                    return default_url_fetcher((Path(pasta) / rel).as_uri(), *a, **kw)
        return default_url_fetcher(url, *a, **kw)

    pdf = HTML(string=html, base_url=base, url_fetcher=buscar).write_pdf()
    r = HttpResponse(pdf, content_type='application/pdf')
    r['Content-Disposition'] = f'inline; filename="{nome}"'
    return r


def boletim_pdf(request, ed):
    """PDF da edição com os bairros da pessoa."""
    from . import boletim
    k, c, e = _edicao_boletim(ed)
    ctx = boletim.contexto(c, boletim.bairros_do(request.user))
    ctx.update(edicao=k, pdf=True)
    return _pdf_ou_impressao(request, 'observatorio/boletim_edicao.html', ctx, f'boletim-conjuntura-{c["ref_caged"]}.pdf',
                             reverse('boletim_ver', args=[ed]))


def _codigos_negocio(request):
    """Negócios pedidos na URL (?n=) ou, sem isso, os guardados no perfil."""
    if 'n' in request.GET:
        return [x for x in request.GET.getlist('n') if x.isdigit()][:5]
    p = getattr(request.user, 'perfil', None)
    return list(p.negocios_boletim.order_by('pk').values_list('codigo', flat=True)) if p else []


@login_required(login_url='entrar')
def boletim_negocio(request, ed):
    """Visão do negócio da edição: documento à parte, só existe para meses que a gestão já publicou."""
    from . import boletim_negocio as bn
    k, c, e = _edicao_boletim(ed)
    ctx = bn.contexto(_codigos_negocio(request))
    ctx.update(edicao=k, c=c, imprimir=bool(request.GET.get('imprimir')), consulta=request.GET.urlencode())
    return render(request, 'observatorio/boletim_negocio.html', ctx)


@login_required(login_url='entrar')
def boletim_negocio_pdf(request, ed):
    from . import boletim_negocio as bn
    k, c, e = _edicao_boletim(ed)
    ctx = bn.contexto(_codigos_negocio(request))
    ctx.update(edicao=k, c=c, pdf=True)
    url = reverse('boletim_negocio', args=[ed]) + ('?' + request.GET.urlencode() if request.GET else '')
    return _pdf_ou_impressao(request, 'observatorio/boletim_negocio.html', ctx, f'boletim-meu-negocio-{c["ref_caged"]}.pdf', url)


@login_required(login_url='entrar')
@require_POST
def boletim_salvar_negocios(request):
    p, _ = m.PerfilUsuario.objects.get_or_create(usuario=request.user)
    cods = list(dict.fromkeys(c for c in request.POST.getlist('n') if c.isdigit()))
    atividades = {a.codigo: a for a in m.Atividade.objects.filter(codigo__in=cods)}
    p.negocios_boletim.set([atividades[c] for c in cods if c in atividades][:5])
    return redirect(reverse('boletins') + '?negocios=1#negocio')


@login_required(login_url='entrar')
@require_GET
def boletim_buscar_negocio(request):
    from . import boletim_negocio as bn
    return JsonResponse({'itens': [{'codigo': c, 'descricao': d, 'apelido': a} for c, d, a in bn.buscar(request.GET.get('q'))]})


@login_required(login_url='entrar')
@require_POST
def boletim_salvar_bairros(request):
    p, _ = m.PerfilUsuario.objects.get_or_create(usuario=request.user)
    cods = [c for c in request.POST.getlist('b') if c]
    p.bairros_boletim.set(m.Bairro.objects.filter(codigo__in=cods))
    return redirect(reverse('boletins') + '?salvo=1')


def _legal(nome):
    def view(request):
        from . import identidade
        enc = identidade.encarregado()
        return render(request, f'observatorio/{nome}.html', {'contato': enc['email'], 'encarregado': enc,
                                                              'versao': identidade.VERSAO_LEGAL, 'vigencia': identidade.VIGENCIA_LEGAL})
    return view


termos = _legal('termos')
privacidade = _legal('privacidade')


@cache_control(no_store=True)
@require_http_methods(['GET', 'POST'])
def boletim_confirmar(request, chave):
    from . import boletim

    try:
        codigo = signing.loads(chave, salt=boletim.SAL_CONFIRMACAO, max_age=boletim.VALIDADE_CONFIRMACAO)
        inscricao = m.InscricaoBoletim.objects.filter(chave=codigo).first()
    except signing.BadSignature:
        inscricao = None
    if inscricao and request.method == 'POST' and inscricao.confirmada_em is None:
        inscricao.confirmada_em = timezone.now()
        m.InscricaoBoletim.objects.filter(pk=inscricao.pk, confirmada_em__isnull=True).update(
            confirmada_em=inscricao.confirmada_em,
        )
    return render(request, 'observatorio/boletim_confirmar.html', {
        'valido': inscricao is not None, 'feito': bool(inscricao and inscricao.confirmada_em),
    })


@csrf_exempt
@cache_control(no_store=True)
@require_http_methods(['GET', 'POST'])
def boletim_cancelar(request, token):
    """Descadastro do boletim por link assinado (também aceita o POST de um clique dos clientes de e-mail)."""
    from . import boletim
    usuario = boletim.usuario_do_token(token)
    if usuario is None:
        raise Http404
    feito = False
    if request.method == 'POST':
        with transaction.atomic():
            m.PerfilUsuario.objects.filter(usuario__email__iexact=usuario.email, boletim_conjuntura=True).update(
                boletim_conjuntura=False, atualizado_em=timezone.now(),
            )
            m.InscricaoBoletim.objects.filter(email__iexact=usuario.email).delete()
        feito = True
    return render(request, 'observatorio/boletim_cancelar.html', {'feito': feito, 'novidades': isinstance(usuario, m.InscricaoBoletim)})
