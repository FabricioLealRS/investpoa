"""Modelo único dos e-mails transacionais (confirmações e códigos), com a mesma identidade do boletim. Tabelas e estilos em linha,
para funcionar nos leitores de e-mail. Devolve (html, texto)."""
from html import escape

from django.conf import settings
from django.urls import reverse

AZUL, AZUL_ESCURO, TEXTO, CINZA = '#0027a2', '#182746', '#182746', '#50607a'


def montar(titulo, paragrafos, saudacao='', botao=None, codigo=None, nota='', etiqueta='INVESTPOA'):
    """titulo: faixa azul · paragrafos: lista de textos (aceita <b>) · botao: (rótulo, url) · codigo: número em destaque · nota: aviso pequeno."""
    base = (settings.URL_PUBLICA or '').rstrip('/')
    corpo = ''.join(f'<p style="margin:0 0 14px;font:15px/1.55 Arial,sans-serif;color:{TEXTO}">{p}</p>' for p in paragrafos)
    if codigo:
        corpo += (f'<div style="margin:6px 0 18px;padding:16px;background:#e6effe;border-radius:8px;text-align:center">'
                  f'<div style="font:12px Arial,sans-serif;color:{CINZA};letter-spacing:.06em;margin-bottom:6px">SEU CÓDIGO</div>'
                  f'<div style="font:700 34px/1 Arial,sans-serif;letter-spacing:10px;color:{AZUL}">{escape(codigo)}</div></div>')
    if botao:
        corpo += (f'<p style="margin:6px 0 18px"><a href="{botao[1]}" style="background:{AZUL};color:#fff;text-decoration:none;font:700 15px Arial,sans-serif;'
                  f'padding:12px 24px;border-radius:8px;display:inline-block">{escape(botao[0])}</a></p>'
                  f'<p style="margin:0 0 14px;font:12px/1.5 Arial,sans-serif;color:{CINZA};word-break:break-all">Se o botão não abrir, copie este endereço no navegador:<br>{botao[1]}</p>')
    if nota:
        corpo += f'<p style="margin:0;padding-top:12px;border-top:1px solid #e3e9f5;font:13px/1.5 Arial,sans-serif;color:{CINZA}">{nota}</p>'
    links = ''
    if base:
        links = (f'<a href="{base}" style="color:{CINZA}">investpoa.com.br</a> · <a href="{base}{reverse("privacidade")}" style="color:{CINZA}">Privacidade</a> · '
                 f'<a href="{base}{reverse("termos")}" style="color:{CINZA}">Termos</a><br>')
    ola = f'<p style="margin:0 0 14px;font:700 16px Arial,sans-serif;color:{TEXTO}">{escape(saudacao)}</p>' if saudacao else ''
    html = f'''<!DOCTYPE html><html lang="pt-BR"><body style="margin:0;background:#f3f6fc">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:#fff;border-radius:10px;overflow:hidden">
<tr><td style="background:{AZUL};padding:20px 26px"><div style="font:700 13px Arial,sans-serif;color:#b7ccfc;letter-spacing:.08em">{escape(etiqueta)}</div>
<div style="font:700 22px Arial,sans-serif;color:#fff;margin-top:2px">{escape(titulo)}</div></td></tr>
<tr><td style="padding:24px 26px">{ola}{corpo}</td></tr>
<tr><td style="padding:14px 26px;background:#f3f6fc;font:12px/1.6 Arial,sans-serif;color:{CINZA}">{links}Mensagem automática do InvestPOA, uma iniciativa do Fundo Amanhã em parceria com a Prefeitura de Porto Alegre.</td></tr>
</table></td></tr></table></body></html>'''
    import re
    simples = [re.sub(r'<[^>]+>', '', p) for p in paragrafos]
    linhas = ([saudacao, ''] if saudacao else []) + [t for p in simples for t in (p, '')]
    if codigo:
        linhas += [f'Código: {codigo}', '']
    if botao:
        linhas += [f'{botao[0]}: {botao[1]}', '']
    if nota:
        linhas += [re.sub(r'<[^>]+>', '', nota)]
    return html, '\n'.join(linhas).strip()
