"""Envio de e-mail (boletim e confirmações de conta). Dois caminhos, nesta ordem:

1. API da Brevo, se houver BREVO_API_KEY (+ INVESTPOA_BOLETIM_REMETENTE, validado na Brevo).
2. SMTP do Django, se houver EMAIL_HOST_USER e EMAIL_HOST_PASSWORD (Brevo SMTP ou outro): EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS,
   EMAIL_HOST_USER, EMAIL_HOST_PASSWORD e DEFAULT_FROM_EMAIL (ou INVESTPOA_BOLETIM_REMETENTE).
O nome do remetente vem de INVESTPOA_BOLETIM_REMETENTE_NOME."""
import os

import requests
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

BREVO_URL = 'https://api.brevo.com/v3/smtp/email'


def _via_api():
    return bool(os.environ.get('BREVO_API_KEY') and os.environ.get('INVESTPOA_BOLETIM_REMETENTE'))


def _via_smtp():
    return bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD and
                (os.environ.get('INVESTPOA_BOLETIM_REMETENTE') or settings.DEFAULT_FROM_EMAIL))


def configurado():
    return _via_api() or _via_smtp()


def enviar(para, nome, assunto, html, texto, headers=None, tags=None, remetente=None, reply_to=None):
    if _via_api():
        return _enviar_api(para, nome, assunto, html, texto, headers, tags, remetente, reply_to)
    if _via_smtp():
        return _enviar_smtp(para, nome, assunto, html, texto, headers, tags, remetente, reply_to)
    raise RuntimeError('Configure o envio: BREVO_API_KEY + INVESTPOA_BOLETIM_REMETENTE, ou EMAIL_HOST_USER + EMAIL_HOST_PASSWORD no .env.')


def _enviar_api(para, nome, assunto, html, texto, headers, tags, remetente, reply_to):
    rem = remetente or os.environ['INVESTPOA_BOLETIM_REMETENTE']
    corpo = {'sender': {'name': (os.environ.get('INVESTPOA_BOLETIM_REMETENTE_NOME') or 'InvestPOA'), 'email': rem},
             'to': [{'email': para, 'name': nome or para}], 'subject': assunto, 'htmlContent': html, 'textContent': texto}
    if headers:
        corpo['headers'] = headers
    if tags:
        corpo['tags'] = tags
    if reply_to:
        corpo['replyTo'] = {'email': reply_to}
    r = requests.post(BREVO_URL, timeout=30, headers={'api-key': os.environ['BREVO_API_KEY'], 'accept': 'application/json'}, json=corpo)
    r.raise_for_status()


def _enviar_smtp(para, nome, assunto, html, texto, headers, tags, remetente, reply_to):
    rem = remetente or os.environ.get('INVESTPOA_BOLETIM_REMETENTE') or settings.DEFAULT_FROM_EMAIL
    nome_rem = (os.environ.get('INVESTPOA_BOLETIM_REMETENTE_NOME') or 'InvestPOA')
    de = rem if '<' in rem else f'{nome_rem} <{rem}>'
    cab = dict(headers or {})
    if tags:
        cab['X-Mailin-Tag'] = ','.join(tags)  # etiqueta da Brevo; outros servidores ignoram
    msg = EmailMultiAlternatives(assunto, texto, de, [f'{nome} <{para}>' if nome and nome != para else para], headers=cab,
                                 connection=get_connection(timeout=30), reply_to=[reply_to] if reply_to else None)
    msg.attach_alternative(html, 'text/html')
    msg.send()
