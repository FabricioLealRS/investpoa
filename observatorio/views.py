from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import models as m
from .forms import CadastroForm, PreferenciasForm
from . import payloads


def pagina(nome):
    def view(request):
        return render(request, f'observatorio/{nome}.html')
    return view


def telao(request):
    """Vitrine para telão (exibição contínua). O QR code usa o segno, se instalado; sem ele só aparece o endereço."""
    from django.conf import settings
    from django.urls import reverse
    url = settings.URL_PUBLICA or request.build_absolute_uri(reverse('inicio'))
    return render(request, 'observatorio/telao.html', {'qr_svg': _qr_svg(url), 'url_exibida': url.split('://', 1)[-1].rstrip('/')})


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
            'empresas_ativas': b.ativas, 'aberturas_12m': b.aberturas_12m, 'mei_negocio': b.mei_negocio, 'mei_servico': b.mei_servico,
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
             serie=[{'ano': s.ano, 'ativas': s.ativas, 'aberturas': s.aberturas, 'saidas': s.saidas, 'mei': s.mei,
                     'simples': s.simples, 'saidas_encerramento': s.saidas_encerramento, 'saidas_administrativas': s.saidas_administrativas}
                    for s in b.serie.all()],
             emprego=[{'ano': e.ano, 'vinculos': e.vinculos, 'estabelecimentos': e.estabelecimentos,
                       'remuneracao_media': e.remuneracao_media} for e in b.emprego.all()])
    return JsonResponse(d)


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


@login_required(login_url='entrar')
def preferencias(request):
    """Quem tem conta muda (ou retira) as escolhas de comunicação a qualquer momento."""
    perfil, _ = m.PerfilUsuario.objects.get_or_create(usuario=request.user)
    form = PreferenciasForm(request.POST or None, instance=perfil)
    salvo = False
    if request.method == 'POST' and form.is_valid():
        form.save()
        salvo = True
    return render(request, 'observatorio/preferencias.html', {'form': form, 'salvo': salvo})


def _legal(nome):
    def view(request):
        from django.conf import settings
        return render(request, f'observatorio/{nome}.html', {'contato': settings.CONTATO_PRIVACIDADE, 'versao': m.VERSAO_TERMOS})
    return view


termos = _legal('termos')
privacidade = _legal('privacidade')
