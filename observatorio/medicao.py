"""Medição de uso, sem identificar ninguém: só contadores por dia. Não guarda IP nem navegador; para contar visitantes
distintos usa uma marca que muda todo dia (não dá para ligar um dia ao outro) e é apagada em 2 dias. Ignora robôs, a
gestão e a equipe. Nenhuma falha aqui pode atrapalhar a resposta ao visitante."""
import hashlib
import hmac
import json
import random
import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import models as m

PAGINAS = {'': 'Início', 'mapa': 'Mapa', 'bairros': 'Bairros', 'panorama': 'Panorama das empresas', 'emprego': 'Emprego e renda',
           'setores': 'Setores', 'conjuntura': 'Conjuntura', 'metodologia': 'Metodologia', 'telao': 'Telão', 'boletim': 'Boletim',
           'termos': 'Termos de uso', 'privacidade': 'Privacidade', 'entrar': 'Entrar', 'cadastrar': 'Criar conta', 'perfil': 'Perfil'}
_ROBO = re.compile(r'bot|crawl|spider|slurp|headless|monitor|uptime|curl|wget|python-requests|httpclient|scrapy|preview|facebookexternalhit', re.I)
_MOVEL = re.compile(r'mobi|android|iphone|ipad', re.I)
_VALOR = re.compile(r'^[0-9A-Za-z.\-]{1,12}$')


def _marca(request, dia):
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() or request.META.get('REMOTE_ADDR', '')
    base = f'{dia}|{fwd}|{request.META.get("HTTP_USER_AGENT", "")}'
    return hmac.new(settings.SECRET_KEY.encode(), base.encode(), hashlib.sha256).hexdigest()[:20]


def _somar(modelo, chaves, campo, valor=1):
    """Soma ao contador (cria a linha se não existir; tolera duas requisições ao mesmo tempo)."""
    if modelo.objects.filter(**chaves).update(**{campo: F(campo) + valor}):
        return
    try:
        with transaction.atomic():
            modelo.objects.create(**chaves, **{campo: valor})
    except IntegrityError:
        modelo.objects.filter(**chaves).update(**{campo: F(campo) + valor})


def registrar_visita(request, pagina):
    dia = timezone.localdate()
    ua = request.META.get('HTTP_USER_AGENT', '')
    movel = 1 if _MOVEL.search(ua) else 0
    marca = _marca(request, dia)
    for pg in ('*', pagina):
        chaves = {'dia': dia, 'pagina': pg}
        _somar(m.AcessoDia, chaves, 'visitas')
        if movel:
            _somar(m.AcessoDia, chaves, 'moveis')
        _, novo = m.VisitanteDia.objects.get_or_create(dia=dia, marca=marca, pagina=pg)
        if novo:
            _somar(m.AcessoDia, chaves, 'unicos')
    if random.random() < 0.01:
        m.VisitanteDia.objects.filter(dia__lt=dia - timezone.timedelta(days=2)).delete()


def _conta(request):
    u = getattr(request, 'user', None)
    return bool(u and u.is_authenticated and u.is_staff)


class Medicao:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        resposta = self.get_response(request)
        try:
            if request.method == 'GET' and resposta.status_code == 200 and 'text/html' in resposta.get('Content-Type', ''):
                partes = request.path.strip('/').split('/')
                if partes[0] in PAGINAS and not (partes[0] == 'boletim' and len(partes) > 1 and partes[1] in ('bairros', 'cancelar')):
                    if not _ROBO.search(request.META.get('HTTP_USER_AGENT', '') or 'sem-navegador') and not _conta(request):
                        registrar_visita(request, partes[0] or 'inicio')
        except Exception:  # medir nunca derruba a página
            pass
        return resposta


@csrf_exempt
@require_POST
def evento(request):
    """Consulta feita no mapa (bairro, atividade ou setor escolhido). Só contador; o valor é conferido."""
    try:
        d = json.loads(request.body or b'{}')
        tipo, valor = d.get('t'), str(d.get('v', ''))
        if tipo in dict(m.EventoDia.TIPOS) and _VALOR.match(valor) and not _ROBO.search(request.META.get('HTTP_USER_AGENT', '') or 'sem-navegador') \
                and not _conta(request):
            _somar(m.EventoDia, {'dia': timezone.localdate(), 'tipo': tipo, 'valor': valor}, 'n')
    except Exception:
        pass
    return HttpResponse(status=204)
