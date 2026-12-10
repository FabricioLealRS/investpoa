"""Middlewares de segurança: limite por IP, cabeçalhos extras e cache de páginas autenticadas."""
from django.conf import settings
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers

from . import seguranca as seg

NEGADAS = {400, 401, 403, 404, 405, 429}
_LIVRES = ('/static/',)  # arquivos estáticos não contam no volume (a página do mapa carrega vários)


class LimitePorIP:
    """Fica no começo da pilha: IP bloqueado recebe 429 sem abrir sessão nem consultar o banco.

    Três gatilhos: pedido a caminho de varredura (.env, wp-admin, .php…) bloqueia na hora e por muito tempo; volume
    acima do limite por minuto; excesso de respostas negadas (alguém adivinhando URLs). A equipe logada na gestão
    nunca é bloqueada por volume."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.SEGURANCA_LIMITE_ATIVO:
            return self.get_response(request)
        ip = seg.ip_do_cliente(request)
        if seg.ip_isento(ip):
            return self.get_response(request)
        bloqueio = seg.bloqueio_do_ip(ip)
        if bloqueio:
            return self._barrar(bloqueio)
        caminho = request.path or ''
        if seg.caminho_sensivel(caminho):
            return self._barrar(seg.bloquear_ip(ip, 'Acesso a caminho de varredura', settings.SEGURANCA_VARREDURA_MINUTOS,
                                                escalar=False, detalhes={'caminho': caminho[:200]}))
        livre = caminho.startswith(_LIVRES)
        if not livre and seg.contar_requisicao(ip) > settings.SEGURANCA_REQS_POR_MINUTO:
            return self._barrar(seg.bloquear_ip(ip, 'Volume de requisições acima do limite', detalhes={'caminho': caminho[:200]}))
        resposta = self.get_response(request)
        usuario = getattr(request, 'user', None)
        if usuario is not None and usuario.is_authenticated and usuario.is_staff:
            seg.zerar_requisicoes(ip)
        elif resposta.status_code in NEGADAS and not livre:
            if seg.contar_negada(ip) > settings.SEGURANCA_NEGADAS_MAX:
                seg.bloquear_ip(ip, 'Excesso de respostas negadas (varredura de endereços)',
                                detalhes={'ultimo': caminho[:200], 'status': resposta.status_code})
        return resposta

    @staticmethod
    def _barrar(info):
        minutos = int(info.get('minutos', 15))
        r = HttpResponse(f'Acesso temporariamente bloqueado por excesso de requisições. Tente de novo em até {minutos} minutos.',
                         content_type='text/plain; charset=utf-8', status=429)
        r['Retry-After'] = str(minutos * 60)
        return r


class CabecalhosSeguranca:
    """Content-Security-Policy (em modo só-relatório por padrão), Permissions-Policy e isolamento de janela;
    páginas HTML de quem está logado nunca ficam em cache do navegador (o botão Voltar não mostra a conta depois do logout)."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = (settings.SEGURANCA_CSP or '').strip()
        self.csp_cabecalho = 'Content-Security-Policy' if settings.SEGURANCA_CSP_BLOQUEAR else 'Content-Security-Policy-Report-Only'

    def __call__(self, request):
        r = self.get_response(request)
        r.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()')
        r.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
        r.setdefault('X-Permitted-Cross-Domain-Policies', 'none')
        if (r.get('Content-Type') or '').startswith('text/html'):
            if self.csp and self.csp_cabecalho not in r:
                r[self.csp_cabecalho] = self.csp
            usuario = getattr(request, 'user', None)
            if usuario is not None and usuario.is_authenticated:
                add_never_cache_headers(r)
                r['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
        return r
