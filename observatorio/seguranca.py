"""Defesa contra abuso: IP do cliente, bloqueio temporário de IP e trava de login.

Todo o estado fica no cache `seguranca` (Redis em produção, compartilhado entre os workers do gunicorn). Se o Redis
cair, tudo falha em aberto: ninguém é bloqueado por engano e o site continua no ar. Nada aqui guarda IP em banco; os
contadores expiram sozinhos. Eventos importantes vão para o log `investpoa.seguranca`."""
import ipaddress
import logging
import re
import time

from django.conf import settings
from django.core.cache import caches

log = logging.getLogger('investpoa.seguranca')

_BLOQUEIO = 'sec:bloqueio:{ip}'
_REINCIDENCIA = 'sec:reinc:{ip}'
_REQS = 'sec:reqs:{ip}:{janela}'
_NEGADAS = 'sec:neg:{ip}'
_FALHAS = 'sec:login:{escopo}'
_UMA_VEZ = 'sec:uma:{marca}'


def _cfg(nome, padrao):
    return getattr(settings, nome, padrao)


def _cache():
    return caches['seguranca']


def _incr(chave, ttl):
    """Soma 1 e devolve o total; 0 se o cache estiver fora do ar (limites ficam desligados)."""
    try:
        c = _cache()
        c.add(chave, 0, ttl)
        return c.incr(chave)
    except Exception:
        return 0


def _ler(chave):
    try:
        return _cache().get(chave)
    except Exception:
        return None


# ── IP do cliente ────────────────────────────────────────────────────────────
def _ip_valido(valor):
    try:
        return str(ipaddress.ip_address((valor or '').strip()))
    except ValueError:
        return None


def ip_do_cliente(request):
    """O nginx (que só aceita conexões vindas do Cloudflare) grava o IP real em X-Real-IP e fala com o gunicorn por
    socket (REMOTE_ADDR vazio ou local). Só nesse caso o cabeçalho vale; quem chega de outro lugar não consegue forjá-lo."""
    meta = request.META
    peer = _ip_valido(meta.get('REMOTE_ADDR'))
    if peer is None or ipaddress.ip_address(peer).is_loopback:
        return _ip_valido(meta.get('HTTP_X_REAL_IP')) or peer
    return peer


def ip_isento(ip):
    """Rede interna, o próprio servidor e a lista INVESTPOA_IPS_LIBERADOS nunca são bloqueados."""
    if not ip:
        return True
    obj = ipaddress.ip_address(ip)
    if obj.is_loopback or obj.is_private:
        return True
    for item in _cfg('SEGURANCA_IPS_LIBERADOS', []):
        try:
            if obj in ipaddress.ip_network(item, strict=False):
                return True
        except ValueError:
            continue
    return False


# ── Caminhos de varredura ────────────────────────────────────────────────────
# Rotas que nenhuma pessoa legítima pede neste site (Django, sem PHP nem WordPress): um acesso já é varredura.
_SENSIVEIS = re.compile('|'.join((
    r'(^|/)\.(env|git|aws|ssh|svn|hg|htaccess|htpasswd|vscode|idea|ds_store|npmrc|bash_history)',
    r'(^|/)id_rsa', r'\.php(/|$)', r'wp-admin', r'wp-login', r'wp-content', r'wp-includes', r'xmlrpc',
    r'phpmyadmin', r'(^|/)pma(/|$)', r'adminer', r'^/vendor/', r'(^|/)cgi-bin/', r'(^|/)actuator(/|$)',
    r'(^|/)(backup|dump)\.(sql|zip|tar|gz)',
)), re.I)


def caminho_sensivel(caminho):
    return bool(caminho) and bool(_SENSIVEIS.search(caminho))


# ── Bloqueio de IP ───────────────────────────────────────────────────────────
def bloqueio_do_ip(ip):
    return _ler(_BLOQUEIO.format(ip=ip))


def bloquear_ip(ip, motivo, minutos=None, escalar=True, detalhes=None):
    """Bloqueia o IP. A cada reincidência em 24 h o tempo dobra (com teto, exceto varredura)."""
    base = minutos or _cfg('SEGURANCA_BLOQUEIO_MINUTOS', 15)
    try:
        c = _cache()
        if escalar:
            vezes = _incr(_REINCIDENCIA.format(ip=ip), 86400) or 1
            base = min(base * 2 ** (vezes - 1), _cfg('SEGURANCA_BLOQUEIO_TETO', 60))
        info = {'minutos': base, 'motivo': motivo, 'em': int(time.time())}
        c.set(_BLOQUEIO.format(ip=ip), info, base * 60)
    except Exception:
        info = {'minutos': base, 'motivo': motivo}
    log.warning('IP %s bloqueado por %s min: %s %s', ip, base, motivo, detalhes or '')
    return info


def desbloquear_ip(ip):
    try:
        _cache().delete_many([_BLOQUEIO.format(ip=ip), _REINCIDENCIA.format(ip=ip)])
    except Exception:
        pass


def contar_requisicao(ip):
    return _incr(_REQS.format(ip=ip, janela=int(time.time() // 60)), 120)


def zerar_requisicoes(ip):
    try:
        _cache().delete(_REQS.format(ip=ip, janela=int(time.time() // 60)))
    except Exception:
        pass


def contar_negada(ip):
    return _incr(_NEGADAS.format(ip=ip), _cfg('SEGURANCA_JANELA_NEGADAS', 300))


def uma_vez(marca, ttl=300):
    """True só na primeira vez dentro de `ttl` segundos: evita que um atacante encha o log."""
    return _incr(_UMA_VEZ.format(marca=marca), ttl) == 1


def turnstile_ativo():
    return bool(settings.TURNSTILE_CHAVE_SITE and settings.TURNSTILE_CHAVE_SECRETA)


def turnstile_valido(request):
    """Confere com a Cloudflare o desafio resolvido no navegador. Se a Cloudflare não responder, deixa passar (as outras proteções continuam)."""
    import requests
    token = request.POST.get('cf-turnstile-response', '')
    if not token:
        return False
    try:
        r = requests.post('https://challenges.cloudflare.com/turnstile/v0/siteverify', timeout=5,
                          data={'secret': settings.TURNSTILE_CHAVE_SECRETA, 'response': token, 'remoteip': ip_do_cliente(request) or ''})
        return bool(r.json().get('success'))
    except Exception as erro:
        logging.getLogger(__name__).warning('Turnstile indisponível: %s', type(erro).__name__)
        return True


def permitir_formulario(request, finalidade, limite):
    """Limita formulários públicos que geram e-mail a uma janela de 10 minutos."""
    ip = ip_do_cliente(request)
    return 0 < _incr(f'sec:formulario:{finalidade}:{ip}', 600) <= limite


# ── Trava de login (por IP e por conta) ──────────────────────────────────────
def _escopos(usuario, ip):
    out = []
    if ip:
        out.append(f'ip:{ip}')
    if usuario:
        out.append(f'u:{usuario.strip().lower()[:150]}')
    return out


def registrar_falha_login(usuario, ip):
    maximo, minutos = _cfg('SEGURANCA_LOGIN_TENTATIVAS', 5), _cfg('SEGURANCA_LOGIN_BLOQUEIO_MINUTOS', 15)
    for escopo in _escopos(usuario, ip):
        chave = _FALHAS.format(escopo=escopo)
        n = _incr(chave, minutos * 60)
        if n >= maximo:
            try:
                _cache().touch(chave, minutos * 60)
            except Exception:
                pass
            if n == maximo:
                log.warning('Login travado por %s min após %s falhas (%s)', minutos, n, escopo)


def limpar_falhas_login(usuario, ip):
    try:
        _cache().delete_many([_FALHAS.format(escopo=e) for e in _escopos(usuario, ip)])
    except Exception:
        pass


def minutos_de_trava_login(usuario, ip):
    """Minutos que faltam para poder tentar de novo; 0 se pode tentar."""
    maximo, minutos = _cfg('SEGURANCA_LOGIN_TENTATIVAS', 5), _cfg('SEGURANCA_LOGIN_BLOQUEIO_MINUTOS', 15)
    for escopo in _escopos(usuario, ip):
        if (_ler(_FALHAS.format(escopo=escopo)) or 0) >= maximo:
            return minutos
    return 0
