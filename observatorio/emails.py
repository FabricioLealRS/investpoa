"""Identidade visual dos e-mails (boletim e mensagens automáticas): cabeçalho com imagem, rodapé com as instituições e o modelo das
mensagens transacionais. Tabelas e estilos em linha, para funcionar nos leitores de e-mail. As imagens ficam em static/email/."""
import re
from html import escape

from django.conf import settings
from django.urls import reverse

AZUL, TEXTO, CINZA = '#0027a2', '#182746', '#50607a'


def imagem(nome):
    """Endereço completo de uma imagem de static/email (os leitores de e-mail precisam do endereço absoluto)."""
    from django.templatetags.static import static
    return f'{(settings.URL_PUBLICA or "").rstrip("/")}{static("email/" + nome)}'


def cabecalho(arquivo, alto, alt='InvestPOA · Observatório Econômico de Porto Alegre'):
    return (f'<tr><td style="background:{AZUL};line-height:0;font-size:0"><img src="{imagem(arquivo)}" width="600" height="{alto}" alt="{escape(alt)}" '
            f'style="display:block;width:100%;max-width:600px;height:auto;border:0;background:{AZUL};color:#fff;font:700 20px Arial,sans-serif"></td></tr>')


def rodape(extra=''):
    """Rodapé com as duas instituições (imagens com texto alternativo), links e aviso. `extra` vem antes dos links."""
    base = (settings.URL_PUBLICA or '').rstrip('/')
    links = ''
    if base:
        links = (f'<a href="{base}" style="color:{CINZA}">investpoa.com.br</a> · <a href="{base}{reverse("privacidade")}" style="color:{CINZA}">Privacidade</a> · '
                 f'<a href="{base}{reverse("termos")}" style="color:{CINZA}">Termos de uso</a>')
    return f'''<tr><td style="padding:18px 26px 6px;background:#fff;border-top:1px solid #e3e9f5">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="font:12px/1.4 Arial,sans-serif;color:{CINZA};vertical-align:middle;width:26%;text-align:right;padding-right:8px">Uma iniciativa do</td>
<td style="vertical-align:middle;width:18%"><img src="{imagem('fundo-amanha.png')}" width="65" height="31" alt="Fundo Amanhã" style="display:block;border:0;color:{AZUL};font:700 12px Arial,sans-serif"></td>
<td style="font:12px/1.4 Arial,sans-serif;color:{CINZA};vertical-align:middle;width:30%;text-align:right;padding-right:8px">em parceria com a</td>
<td style="vertical-align:middle;width:26%"><img src="{imagem('prefeitura-porto-alegre.png')}" width="65" height="44" alt="Prefeitura de Porto Alegre" style="display:block;border:0;color:{TEXTO};font:700 12px Arial,sans-serif"></td>
</tr></table></td></tr>
<tr><td style="padding:10px 26px 20px;background:#fff;font:12px/1.6 Arial,sans-serif;color:{CINZA}">{extra}{links}</td></tr>'''


def montar(titulo, paragrafos, saudacao='', botao=None, codigo=None, nota='', etiqueta='INVESTPOA'):
    """Mensagem automática. titulo: faixa azul · paragrafos: lista de textos (aceita <b>) · botao: (rótulo, url) · codigo: número em destaque · nota: aviso pequeno.
    Devolve (html, texto)."""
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
    ola = f'<p style="margin:0 0 14px;font:700 16px Arial,sans-serif;color:{TEXTO}">{escape(saudacao)}</p>' if saudacao else ''
    html = f'''<!DOCTYPE html><html lang="pt-BR"><body style="margin:0;background:#f3f6fc">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#fff;border-radius:10px;overflow:hidden">
{cabecalho('topo-curto.png', 96)}
<tr><td style="background:{AZUL};padding:6px 26px 16px"><div style="font:700 11px Arial,sans-serif;color:#b7ccfc;letter-spacing:.1em">{escape(etiqueta)}</div>
<div style="font:700 22px Arial,sans-serif;color:#fff;margin-top:3px">{escape(titulo)}</div></td></tr>
<tr><td style="padding:24px 26px;background:#fff">{ola}{corpo}</td></tr>
{rodape('Mensagem automática do InvestPOA. ')}
</table></td></tr></table></body></html>'''
    simples = [re.sub(r'<[^>]+>', '', p) for p in paragrafos]
    linhas = ([saudacao, ''] if saudacao else []) + [t for p in simples for t in (p, '')]
    if codigo:
        linhas += [f'Código: {codigo}', '']
    if botao:
        linhas += [f'{botao[0]}: {botao[1]}', '']
    if nota:
        linhas += [re.sub(r'<[^>]+>', '', nota)]
    return html, '\n'.join(linhas).strip()
