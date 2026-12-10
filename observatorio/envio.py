"""Envio de e-mail pela API da Brevo (boletim e confirmações de conta). Variáveis: BREVO_API_KEY, INVESTPOA_BOLETIM_REMETENTE
(remetente validado na Brevo) e INVESTPOA_BOLETIM_REMETENTE_NOME."""
import os

import requests

BREVO_URL = 'https://api.brevo.com/v3/smtp/email'


def configurado():
    return bool(os.environ.get('BREVO_API_KEY') and os.environ.get('INVESTPOA_BOLETIM_REMETENTE'))


def enviar(para, nome, assunto, html, texto, headers=None, tags=None, remetente=None):
    chave = os.environ.get('BREVO_API_KEY')
    rem = remetente or os.environ.get('INVESTPOA_BOLETIM_REMETENTE')
    if not chave or not rem:
        raise RuntimeError('Defina BREVO_API_KEY e INVESTPOA_BOLETIM_REMETENTE (remetente validado na Brevo).')
    corpo = {'sender': {'name': os.environ.get('INVESTPOA_BOLETIM_REMETENTE_NOME', 'InvestPOA'), 'email': rem},
             'to': [{'email': para, 'name': nome or para}], 'subject': assunto, 'htmlContent': html, 'textContent': texto}
    if headers:
        corpo['headers'] = headers
    if tags:
        corpo['tags'] = tags
    r = requests.post(BREVO_URL, timeout=30, headers={'api-key': chave, 'accept': 'application/json'}, json=corpo)
    r.raise_for_status()
