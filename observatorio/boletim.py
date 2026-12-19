"""Boletim de conjuntura: monta o conteúdo mensal (mesmas contas da página Conjuntura) e envia pela API da Brevo.

Só dados agregados da cidade. O envio vai para quem aceitou no perfil ou confirmou a inscrição por e-mail.
O descadastramento é por link assinado. Variáveis: BREVO_API_KEY, INVESTPOA_BOLETIM_REMETENTE,
INVESTPOA_BOLETIM_REMETENTE_NOME e INVESTPOA_URL_PUBLICA."""
from dataclasses import dataclass
from html import escape

from django.conf import settings
from django.core import signing
from django.urls import reverse

from . import boletim_mercado as bm
from . import models as m
from . import payloads

MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
SAL = 'boletim-cancelar'
SAL_CONFIRMACAO = 'boletim-confirmar-inscricao'
VALIDADE_CONFIRMACAO = 2 * 24 * 60 * 60


def num(v):
    return '–' if v is None else f'{round(v):,}'.replace(',', '.')


def sinal(v):
    return '–' if v is None else ('+' if v >= 0 else '−') + num(abs(v))


def pct(v):
    return f'{v:.1f}'.replace('.', ',') + '%'


def extenso(mes):
    a, mm = mes.split('-')
    return f'{MESES[int(mm) - 1]} de {a}'


def soma(lista, fim, tam):
    if fim - tam + 1 < 0 or fim >= len(lista):
        return None
    janela = lista[fim - tam + 1:fim + 1]
    return None if any(x is None for x in janela) else sum(janela)


def variacao(a, b):
    return None if a is None or not b else 100 * (a / b - 1)


@dataclass
class Boletim:
    chave: str
    assunto: str
    numeros: list      # [(valor, rótulo)]
    frases: list
    ref_caged: str
    ref_cnpj: str
    cidade: dict = None   # séries para os gráficos
    bairros: dict = None  # resumo de cada bairro (página 2)
    envio_id: int = None

    @property
    def mes(self):
        return self.ref_caged

    @classmethod
    def de_edicao(cls, edicao):
        """Reconstrói a edição publicada (o que está guardado), para enviar exatamente o que a pessoa vê no site."""
        c = edicao.conteudo
        return cls(f'mes:{edicao.mes}', c.get('assunto') or f'Boletim de conjuntura de Porto Alegre · {extenso(edicao.mes)}',
                   [tuple(x) for x in c['numeros']], c['frases'], c['ref_caged'], c['ref_cnpj'], c.get('cidade'), c.get('bairros'))

    def conteudo(self):
        return {'numeros': self.numeros, 'frases': self.frases, 'ref_caged': self.ref_caged, 'ref_cnpj': self.ref_cnpj,
                'cidade': self.cidade, 'bairros': self.bairros}


INICIO = '2026-01'   # o primeiro boletim é o de janeiro de 2026


def edicoes():
    return {e.fonte: e for e in m.EdicaoDados.objects.filter(fonte__in=['caged', 'cnpj'])}


def _reais(v):
    return 'R$ ' + f'{v:,.0f}'.replace(',', '.')


def meses_disponiveis(E=None, T=None):
    """Meses (de 01/2026 em diante) com o CAGED e o cadastro de CNPJ já completos. O último mês do cadastro vem incompleto e fica de fora."""
    E = E or payloads.dados_emprego()
    T = T or payloads.dados_territorial()
    caged = {x[0] for x in E['caged']['meses']}
    cadastro = set(((T.get('mensal') or {}).get('meses') or [])[:-1])
    return sorted(x for x in caged & cadastro if x >= INICIO)


def montar(mes=None):
    """Monta a edição de um mês (o mais recente disponível, se não for dito) só com o que é daquele mês: CAGED, cadastro de CNPJ e ISS."""
    ed = edicoes()
    if 'caged' not in ed or 'cnpj' not in ed:
        raise RuntimeError('Faltam as edições do CAGED e/ou do CNPJ carregadas.')
    E, T, J = payloads.dados_emprego(), payloads.dados_territorial(), payloads.caged_janelas()
    disponiveis = meses_disponiveis(E, T)
    if not disponiveis:
        raise RuntimeError(f'Ainda não há mês completo de {extenso(INICIO)} em diante.')
    mes = mes or disponiveis[-1]
    if mes not in disponiveis:
        raise RuntimeError(f'O mês {mes} não tem dados completos.')
    meses = E['caged']['meses']
    nomes = [x[0] for x in meses]
    u = nomes.index(mes)
    saldo_mes = [a - d for _, a, d in meses]
    s12, s12ant = soma(saldo_mes, u, 12), soma(saldo_mes, u - 12, 12)
    adm12, des12 = soma([x[1] for x in meses], u, 12), soma([x[2] for x in meses], u, 12)
    estoque = (E.get('vinculos_ativos') or 0) - (E.get('vinculos_publicos') or 0)
    M = T.get('mensal') or {}
    mm = M.get('meses') or []
    um = mm.index(mes)
    g = lambda k, fim: soma(M[k], fim, 12) if M.get(k) else None
    ab_mes, enc_mes = M['ab'][um], M['sai_enc'][um]
    ab12, ab12ant = g('ab', um), g('ab', um - 12)
    enc12, enc12ant, adm_saidas = g('sai_enc', um), g('sai_enc', um - 12), g('sai_adm', um)
    iss = _iss_mensal()
    iss_mes = iss.get(mes)
    setores = _setores_ate(E, mes, nomes)

    numeros = [(sinal(saldo_mes[u]), f'saldo de empregos com carteira em {extenso(mes)}'),
               (sinal(s12), f'saldo de empregos em 12 meses até {extenso(mes)}'),
               (num(ab_mes), f'empresas abertas em {extenso(mes)} (inclui MEI)'),
               (num(enc_mes), f'encerramentos pedidos pelas empresas em {extenso(mes)}')]
    frases = []
    f = (f'Em {extenso(mes)}, Porto Alegre {"criou" if saldo_mes[u] >= 0 else "perdeu"} {num(abs(saldo_mes[u]))} empregos com carteira '
         f'({num(meses[u][1])} admissões e {num(meses[u][2])} desligamentos)')
    if u >= 12:
        f += f'; em {extenso(nomes[u - 12])} o saldo foi {sinal(saldo_mes[u - 12])}.'
    else:
        f += '.'
    frases.append(f)
    if s12 is not None:
        f = (f'Nos 12 meses até {extenso(mes)}, o saldo foi de {sinal(s12)} empregos '
             f'({num(adm12)} admissões e {num(des12)} desligamentos)')
        f += f', {"acima" if s12 >= s12ant else "abaixo"} do saldo dos 12 meses anteriores ({sinal(s12ant)}).' if s12ant is not None else '.'
        frases.append(f)
        if estoque:
            frases.append(f'Isso equivale a {pct(100 * s12 / estoque)} do emprego privado formal da cidade (RAIS {E.get("ano_rais")}).')
    if len(setores) >= 2:
        pos = [x for x in setores if x[1] > 0][:2]
        neg = [x for x in setores if x[1] < 0][-2:][::-1]
        if pos:
            frases.append('Quem mais contratou: ' + ' e '.join(f'{x[0].lower()} ({sinal(x[1])})' for x in pos) + '.')
        if neg:
            frases.append('Quem mais cortou: ' + ' e '.join(f'{x[0].lower()} ({sinal(x[1])})' for x in neg) + '.')
    mei_mes = M['mei_ab'][um] if M.get('mei_ab') else None
    sep = f' ({num(mei_mes)} MEI e {num(ab_mes - mei_mes)} de outros tipos)' if mei_mes is not None and ab_mes is not None else ''
    f = f'No cadastro de CNPJ, {num(ab_mes)} empresas abriram em {extenso(mes)}{sep} e {num(enc_mes)} pediram baixa'
    if ab12 is not None:
        v = variacao(ab12, ab12ant)
        f += f'. Nos 12 meses até o mês, foram {num(ab12)} aberturas'
        if v is not None:
            f += f', {pct(abs(v))} {"a mais" if v >= 0 else "a menos"} que nos 12 meses anteriores'
    frases.append(f + '.')
    if enc12 is not None and enc12ant is not None:
        ve = variacao(enc12, enc12ant)
        frases.append(f'Os encerramentos pedidos pelas próprias empresas somaram {num(enc12)} em 12 meses'
                      + (f' ({"+" if ve >= 0 else "−"}{pct(abs(ve))} frente aos 12 meses anteriores)' if ve is not None else '')
                      + f'. As saídas administrativas da Receita, que limpam o cadastro de empresas já paradas, foram {num(adm_saidas)}.')
    if iss_mes is not None:
        frase = f'A arrecadação de ISS de Porto Alegre em {extenso(mes)} foi de {_reais(iss_mes)}'
        i12 = soma([iss.get(x) for x in sorted(iss)], sorted(iss).index(mes), 12) if mes in iss else None
        frases.append(frase + (f', e {_reais(i12)} nos 12 meses até o mês.' if i12 is not None else '.'))
    cidade = {
        'caged': [[x[0], x[1], x[2]] for x in meses[:u + 1][-36:]],
        'empresas': {'meses': mm[:um + 1][-24:], 'ab': M['ab'][:um + 1][-24:], 'enc': M['sai_enc'][:um + 1][-24:]},
        'setores': [[nome, saldo] for nome, saldo in setores],
        'estoque': estoque, 'ano_rais': E.get('ano_rais'), 'iss_mes': iss_mes,
        'mercado': bm.mercado(E, J, mes), 'ocupacoes': bm.ocupacoes(E, J, mes), 'empresas_mei': bm.empresas(T, mes),
        'comparacao': bm.comparacao(E, mes), 'sobrevivencia': bm.sobrevivencia(T),
    }
    return Boletim(f'mes:{mes}', f'Boletim de conjuntura de Porto Alegre · {extenso(mes)}', numeros, frases,
                   mes, mes, cidade, _bairros(ed['cnpj'].referencia, M, um, E))


def _setores_ate(E, mes, nomes):
    """Saldo de empregos por setor nos 12 meses até `mes`: [[nome, saldo]], do maior para o menor. Vazio se a série mensal por setor não estiver carregada."""
    mensal = E['caged'].get('setores_mensal')
    u = nomes.index(mes)
    if mensal and u >= 11:
        janela = nomes[u - 11:u + 1]
        letras = {x[0]: x[1] for x in E['caged']['setores_12m']}
        saldos = []
        for letra, serie in mensal.items():
            if letra in letras and all(x in serie for x in janela):
                saldos.append([letras[letra], sum(serie[x][0] - serie[x][1] for x in janela)])
        return sorted(saldos, key=lambda x: -x[1])
    if mes == nomes[-1]:   # carga antiga: só os 12 meses mais recentes
        return sorted(([x[1], x[2] - x[3]] for x in E['caged']['setores_12m']), key=lambda x: -x[1])
    return []


def conteudo_publicavel(b):
    return {**b.conteudo(), 'mes': b.mes, 'assunto': b.assunto}


def atualizar_publicadas():
    """Refaz as edições já publicadas com os dados mais recentes (a página muda, mas nenhum e-mail é reenviado). Devolve os meses atualizados."""
    feitas = []
    for e in m.EdicaoBoletim.objects.all():
        try:
            e.conteudo = conteudo_publicavel(montar(e.mes))
        except RuntimeError:
            continue   # sem dados completos agora: fica como estava
        e.save(update_fields=['conteudo', 'atualizada_em'])
        feitas.append(e.mes)
    return feitas


def _iss_mensal():
    """ISS arrecadado em cada mês (R$), se a fonte estiver carregada."""
    from . import indicadores_iss
    try:
        dados = indicadores_iss.para_pagina('conjuntura')
    except Exception:
        return {}
    return {linha[0]: linha[1] for linha in (dados or {}).get('serie', []) if linha[1] is not None}


def _bairros(ref_cnpj, M=None, um=None, E=None):
    """Resumo de cada bairro para a página 2 (guardado na edição, para a página não mudar depois)."""
    secoes = {s.letra: s.nome for s in m.Secao.objects.all()}
    ano_parcial = int(ref_cnpj[:4]) if int(ref_cnpj[5:7]) < 12 else None
    emprego = {}
    for e in m.EmpregoBairro.objects.order_by('ano'):
        emprego[e.bairro_id] = e
    mensal = (M or {}).get('bairros')
    out = {}
    for b in m.Bairro.objects.prefetch_related('serie'):
        serie = [[s.ano, s.ativas, s.aberturas, s.saidas] for s in b.serie.all()]
        serie_mei = [s.mei for s in b.serie.all()]
        em = emprego.get(b.id)
        top = sorted((b.secoes or {}).items(), key=lambda kv: -kv[1])[:5]
        # Aberturas dos 12 meses até o mês da edição: só com a série mensal por bairro; sem ela, o número seria de outra data.
        ab12 = None
        if mensal is not None and um is not None:
            x = mensal.get(b.codigo)
            ab12 = (soma(x['ab'], um, 12) if x else 0)
        out[b.codigo] = {
            'nome': b.nome, 'ativas': b.ativas, 'aberturas_12m': ab12, 'populacao': b.populacao, 'renda': b.renda_media,
            'idade': round(b.idade_media_empresas, 1) if b.idade_media_empresas is not None else None,
            'vinculos': em.vinculos if em else None, 'rem': em.remuneracao_media if em else None,
            'serie': serie, 'ano_parcial': ano_parcial, 'setores': [[secoes.get(k, k), v] for k, v in top],
            'estabelecimentos': em.estabelecimentos if em else None,
            'mei': serie_mei[-1] if serie_mei else None,
            'mei_pct': round(100 * serie_mei[-1] / serie[-1][1], 1) if serie_mei and serie_mei[-1] is not None and serie and serie[-1][1] else None,
            **(bm.extras_bairro(E or {}, b.codigo, em.vinculos, em.estabelecimentos, em.vinculos_privados, b.populacao) if em else {}),
        }
    return out


def base_url():
    url = (settings.URL_PUBLICA or '').rstrip('/')
    if not url:
        raise RuntimeError('Defina INVESTPOA_URL_PUBLICA: os links do e-mail precisam de endereço completo.')
    return url


def token(usuario):
    valor = {'inscricao': str(usuario.chave)} if isinstance(usuario, m.InscricaoBoletim) else usuario.pk
    return signing.dumps(valor, salt=SAL)


def usuario_do_token(t):
    from django.contrib.auth import get_user_model
    try:
        valor = signing.loads(t, salt=SAL)
    except signing.BadSignature:
        return None
    if isinstance(valor, dict):
        return m.InscricaoBoletim.objects.filter(chave=valor['inscricao'], confirmada_em__isnull=False).first()
    return get_user_model().objects.filter(pk=valor).first()


def enviar_confirmacao(inscricao):
    from . import emails, envio

    chave = signing.dumps(str(inscricao.chave), salt=SAL_CONFIRMACAO)
    link = base_url() + reverse('boletim_confirmar', args=[chave])
    assunto = 'Confirme sua inscrição nas novidades do InvestPOA'
    html, texto = emails.montar(
        assunto,
        ['Alguém usou este endereço para receber as novidades do InvestPOA, o observatório econômico de Porto Alegre. O link para confirmar vale por 48 horas.'],
        botao=('Confirmar inscrição', link),
        nota='Se você não fez o pedido, basta ignorar este e-mail.',
    )
    envio.enviar(inscricao.email, '', assunto, html, texto, tags=['boletim-confirmacao'])


def link_cancelar(usuario):
    return base_url() + reverse('boletim_cancelar', args=[token(usuario)])


def bairros_do(usuario):
    p = getattr(usuario, 'perfil', None) if usuario and usuario.pk else None
    return list(p.bairros_boletim.order_by('nome').values_list('codigo', flat=True)) if p else []


def url_edicao(b):
    return base_url() + reverse('boletim_ver', args=[b.mes])


def _cor_numero(v):
    return '#b42318' if v.startswith(('−', '-')) else '#16794a' if v.startswith('+') else '#0027a2'


def html(b, usuario=None):
    """E-mail: resumo com os números e os bairros da pessoa; o boletim completo, com gráficos, fica na página da edição."""
    from . import emails
    base = base_url()
    cel = ''.join(
        f'<td width="50%" style="padding:6px;vertical-align:top"><div style="background:#fff;border:1px solid #d8e0ef;border-top:3px solid {_cor_numero(v)};border-radius:8px;padding:12px 14px">'
        f'<div style="font:700 28px/1.1 Arial,sans-serif;color:{_cor_numero(v)}">{escape(v)}</div>'
        f'<div style="font:13px/1.4 Arial,sans-serif;color:#50607a;margin-top:4px">{escape(r)}</div></div></td>' + ('</tr><tr>' if i % 2 else '')
        for i, (v, r) in enumerate(b.numeros))
    mer = (b.cidade or {}).get('mercado') or {}
    extras = [(_reais(mer['adm_cidade']), 'salário mediano de admissão, 12 meses até o mês'),
              (_reais(mer['mediana']), f'remuneração mediana de quem já tem carteira (RAIS {mer.get("ano_rais")})')] if mer.get('adm_cidade') and mer.get('mediana') else []
    cel += ''.join(
        f'<td width="50%" style="padding:6px;vertical-align:top"><div style="background:#fff;border:1px solid #d8e0ef;border-top:3px solid #3866ae;border-radius:8px;padding:12px 14px">'
        f'<div style="font:700 28px/1.1 Arial,sans-serif;color:#3866ae">{escape(v)}</div>'
        f'<div style="font:13px/1.4 Arial,sans-serif;color:#50607a;margin-top:4px">{escape(r)}</div></div></td>' + ('</tr><tr>' if i % 2 else '')
        for i, (v, r) in enumerate(extras))
    frases = ''.join(f'<p style="margin:0 0 12px;font:15px/1.55 Arial,sans-serif;color:#182746">{escape(f)}</p>' for f in b.frases[:3])
    cards = ''
    achados = [x for x in ((b.bairros or {}).get(cod) for cod in bairros_do(usuario)) if x]
    for i, x in enumerate(achados):
        if True:
            cards += (f'<td width="50%" style="padding:6px;vertical-align:top"><div style="border:1px solid #d8e0ef;border-left:4px solid #0027a2;border-radius:8px;padding:12px 14px;background:#fff">'
                      f'<div style="font:700 15px Arial,sans-serif;color:#182746">{escape(x["nome"])}</div>'
                      f'<div style="font:700 22px Arial,sans-serif;color:#0027a2;margin-top:6px">{num(x["ativas"])}</div><div style="font:12px Arial,sans-serif;color:#50607a">empresas ativas</div>'
                      f'<div style="font:700 22px Arial,sans-serif;color:#0027a2;margin-top:8px">{num(x["aberturas_12m"])}</div><div style="font:12px Arial,sans-serif;color:#50607a">abertas em 12 meses</div></div></td>' + ('</tr><tr>' if i % 2 and i < len(achados) - 1 else ''))
    if cards:
        bloco_bairros = (f'<p style="margin:22px 0 4px;font:700 16px Arial,sans-serif;color:#182746">Seus bairros</p>'
                         f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cards}</tr></table>')
    else:
        if isinstance(usuario, m.InscricaoBoletim):
            convite = f'<a href="{base}{reverse("cadastrar")}" style="color:#0027a2">Crie uma conta</a> para escolher os bairros e personalizar seu boletim.'
        else:
            convite = f'Escolha seus bairros no <a href="{base}{reverse("perfil")}" style="color:#0027a2">seu perfil</a> para receber a página deles no boletim.'
        bloco_bairros = (f'<p style="margin:18px 0;padding:12px 14px;background:#f3f6fc;border-radius:8px;'
                         f'font:14px/1.5 Arial,sans-serif;color:#50607a">{convite}</p>')
    nome = getattr(usuario, 'first_name', '')
    saudacao = f'Olá, {escape(nome)}.' if nome else 'Olá.'
    extra = ''
    if usuario:
        extra = f'Você solicitou este boletim. <a href="{link_cancelar(usuario)}" style="color:#50607a">Deixar de receber</a>'
        if not isinstance(usuario, m.InscricaoBoletim):
            extra += f' · <a href="{base}{reverse("perfil")}" style="color:#50607a">Seu perfil</a>'
        extra += '<br>'
    return f'''<!DOCTYPE html><html lang="pt-BR"><body style="margin:0;background:#f3f6fc">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:20px 10px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#fff;border-radius:10px;overflow:hidden">
{emails.cabecalho('topo-boletim.png', 200)}
<tr><td style="background:#0027a2;padding:14px 26px 18px"><div style="font:700 11px Arial,sans-serif;color:#b7ccfc;letter-spacing:.1em">BOLETIM DE CONJUNTURA</div>
<div style="font:700 24px Arial,sans-serif;color:#fff;margin-top:3px">Porto Alegre · {escape(extenso(b.ref_caged))}</div></td></tr>
<tr><td style="padding:24px 20px 8px;background:#f3f6fc"><p style="margin:0 6px 12px;font:15px/1.5 Arial,sans-serif;color:#182746">{saudacao} O que mudou na economia de Porto Alegre:</p>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>{cel}</tr></table></td></tr>
<tr><td style="padding:18px 26px 8px;background:#fff">{frases}{bloco_bairros}
<p style="margin:22px 0"><a href="{url_edicao(b)}" style="background:#0027a2;color:#fff;text-decoration:none;font:700 15px Arial,sans-serif;padding:13px 26px;border-radius:8px;display:inline-block">Abrir o boletim completo, com salários, ocupações e gráficos →</a></p>
<p style="margin:0 0 12px;font:12px/1.5 Arial,sans-serif;color:#50607a">Fontes: Novo CAGED e RAIS (Ministério do Trabalho e Emprego, CAGED referência {escape(b.ref_caged)}) e cadastro de CNPJ (Receita Federal, edição {escape(b.ref_cnpj)}). Dados agregados; cadastro de CNPJ é registro administrativo, não pesquisa econômica.</p></td></tr>
{emails.rodape(extra)}
</table></td></tr></table></body></html>'''


def texto(b, usuario=None):
    linhas = [b.assunto, ''] + [f'{v}  {r}' for v, r in b.numeros] + [''] + b.frases + ['', f'Boletim completo, com gráficos: {url_edicao(b)}']
    if usuario:
        linhas += ['', f'Deixar de receber: {link_cancelar(usuario)}']
    return '\n'.join(linhas)


def destinatarios():
    enderecos = {}
    perfis = m.PerfilUsuario.objects.filter(boletim_conjuntura=True, usuario__is_active=True).exclude(usuario__email='')
    for p in perfis.select_related('usuario').order_by('pk'):
        enderecos.setdefault(p.usuario.email.lower(), p.usuario)
    return list(enderecos.values())


def enviar_edicao(edicao, reenviar=False, aviso=None):
    """Envia a edição publicada a todos os destinatários. Cada mês é enviado uma só vez (a não ser com reenviar=True).
    Devolve (envio, enviado): enviado é False se o mês já tinha sido enviado."""
    import time

    from django.utils import timezone
    b = Boletim.de_edicao(edicao)
    envio, novo = m.BoletimEnvio.objects.get_or_create(chave=b.chave, defaults={'assunto': b.assunto})
    if not novo and not reenviar:
        return envio, False
    b.envio_id = envio.pk
    ok = falhas = 0
    for u in destinatarios():
        try:
            enviar_um(b, u)
            ok += 1
        except Exception as e:  # um endereço ruim não derruba o lote
            falhas += 1
            if aviso:
                aviso(f'Falhou para o destinatário {type(u).__name__} #{u.pk}: {type(e).__name__}')
        time.sleep(0.1)
    envio.destinatarios, envio.falhas, envio.concluido_em = ok, falhas, timezone.now()
    envio.save()
    return envio, True


def enviar_um(b, usuario, email=None, remetente=None):
    """Envia a um destinatário pela Brevo; levanta erro se a Brevo recusar."""
    from . import envio
    link = link_cancelar(usuario)
    envio.enviar(email or usuario.email, getattr(usuario, 'first_name', ''), b.assunto, html(b, usuario), texto(b, usuario),
                 headers={'List-Unsubscribe': f'<{link}>', 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click'},
                 tags=['boletim-conjuntura'], remetente=remetente)


def contexto(c, codigos):
    """Tudo que a página da edição precisa: gráficos da cidade (página 1) e dos bairros escolhidos (página 2)."""
    from . import boletim_visual as v
    cid = c.get('cidade') or {}
    ctx = {'c': c, 'g_saldo': '', 'g_empresas': '', 'g_setores': '', 'mapa_capa': v.capa()}
    cg = cid.get('caged') or []
    if cg:
        saldo = [a - d for _, a, d in cg]
        s12 = [soma(saldo, i, 12) for i in range(len(saldo))]
        rot = [v.mes_rotulo(x[0]) for x in cg][-24:]
        ctx['g_saldo'] = v.linha_area(rot, [('Saldo do mês', saldo[-24:], v.CLARO, False), ('Saldo em 12 meses', s12[-24:], v.AZUL, True)], passo_rotulo=4, w=360, h=215)
    e = cid.get('empresas')
    if e:
        ctx['g_empresas'] = v.barras([v.mes_rotulo(x) for x in e['meses']], [('Aberturas', e['ab'], v.AZUL2), ('Encerramentos', e['enc'], v.VERM)], passo_rotulo=4, w=360, h=215)
    st = cid.get('setores') or []
    if st:
        pos = [x for x in st if x[1] > 0][:5]
        neg = [x for x in st if x[1] < 0][-4:]
        ctx['g_setores'] = v.barras_div([(_curto_setor(nome), s) for nome, s in pos + neg])
    ctx.update(_contexto_cidade(cid))
    paginas = []
    for cod in codigos:
        x = (c.get('bairros') or {}).get(cod)
        if not x:
            continue
        serie = x['serie']
        ano_p = x.get('ano_parcial')
        anos = [s[0] for s in serie]
        completos = [s for s in serie if s[0] != ano_p]
        d = dict(x, codigo=cod, forma=v.forma(cod), mapa=v.mapa([cod], classe='mapa-mini'))
        d['g_estoque'] = v.linha_area([str(s[0]) for s in serie], [('Empresas ativas', [s[1] for s in serie], v.AZUL, True)], w=360, h=82, passo_rotulo=2)
        d['g_fluxo'] = v.barras([str(s[0]) for s in completos], [('Aberturas', [s[2] for s in completos], v.AZUL2), ('Saídas', [s[3] for s in completos], v.VERM)], w=360, h=82, passo_rotulo=2)
        d['g_setores'] = v.barras_h([(_curto_setor(nome), n_) for nome, n_ in x['setores'][:3]], w=640, linha=18)
        saldo_ano = completos[-1][2] - completos[-1][3] if completos else None
        d['saldo_ano'] = saldo_ano
        d['ano_saldo'] = completos[-1][0] if completos else None
        d.update(f_pop=num(x['populacao']) if x.get('populacao') else None, f_ativas=num(x['ativas']), f_ab12=num(x['aberturas_12m']),
                 f_vinc=num(x['vinculos']) if x.get('vinculos') else None, f_renda=num(x['renda']) if x.get('renda') else None,
                 f_saldo=sinal(saldo_ano) if saldo_ano is not None else None,
                 f_idade=str(x['idade']).replace('.', ',') if x.get('idade') is not None else None)
        d['por_mil'] = round(1000 * x['ativas'] / x['populacao']) if x.get('ativas') and x.get('populacao') else None
        d.update(f_emp100=_f1(x.get('emp_por_100')), f_publico=_f1(x.get('pct_publico')), f_porte=_f1(x.get('vinculos_por_estab')),
                 f_rem=num(x['rem']) if x.get('rem') else None,
                 f_mei=num(x['mei']) if x.get('mei') is not None else None, f_mei_pct=_f1(x.get('mei_pct')),
                 f_massa=(None if not x.get('massa') else f'R$ {_f1(x["massa"] / 1e6)} mi' if x['massa'] >= 1e6 else f'R$ {num(x["massa"] / 1e3)} mil'))
        paginas.append(d)
    ctx['bairros'] = paginas
    # Página 2 em diante: dois bairros por folha; a última completa com um convite se sobrar meia página.
    itens = paginas + [None] * (-len(paginas) % 2 or (2 if not paginas else 0))
    ctx['folhas'] = [{'n': ctx['n_bairros'] + i // 2, 'itens': itens[i:i + 2]} for i in range(0, len(itens), 2)]
    return ctx


def _curto_setor(nome, n=32):
    return nome if len(nome) <= n else nome[:n - 1].rstrip(' ,') + '…'


def _f1(v):
    return None if v is None else f'{v:.1f}'.replace('.', ',')


PREENCHIMENTO_MINIMO = 150   # mm de conteúdo (a folha útil tem uns 255): página com menos que isso não é montada, para nunca sobrar um vazio grande


def _mm_leitura(frases):
    return 14 + 9 * -(-len(frases or []) // 2)


def _contexto_cidade(cid):
    """Páginas da cidade além da primeira (salários, ocupações, comparação e sobrevivência), só nas edições que as têm guardadas."""
    from . import boletim_visual as v
    mer, oc, cmp_, sv = cid.get('mercado'), cid.get('ocupacoes'), cid.get('comparacao'), cid.get('sobrevivencia')
    ctx = {'mercado': None, 'ocup': None, 'comp': None, 'sobrev': None, 'emp': None}
    n = 2
    reais = lambda x: 'R$ ' + num(x)
    pc = lambda x: _f1(x) + '%'
    if mer:
        d = dict(mer)
        d['n'] = n
        n += 1
        d['f_fim'] = extenso(mer['janela'][1]) if mer.get('janela') else None
        d['f_adm'] = reais(mer['adm_cidade']) if mer.get('adm_cidade') is not None else None
        d['f_mediana'] = reais(mer['mediana']) if mer.get('mediana') else None
        d['f_p90'] = reais(mer['p90']) if mer.get('p90') else None
        d['f_ate2'] = pc(mer['ate2sm']) if mer.get('ate2sm') is not None else None
        st = mer.get('setores') or []
        if len(st) > 8:
            st = st[:4] + st[-4:]
        d['g_setores_adm'] = v.barras_h([(_curto_setor(x['nome']), x['adm']) for x in st], w=640, linha=17, ml=250, fmt=reais, mr=80) if st else ''
        d['g_faixas'] = v.barras_h([(r, x) for r, x in mer['faixas'] if x is not None], w=360, linha=19, ml=95, fmt=pc, cor=v.AZUL) if mer.get('faixas') else ''
        d['g_tempo'] = v.barras_h([(r, x) for r, x in mer['tempo']], w=360, linha=19, ml=95, fmt=reais, cor=v.AZUL2, mr=70) if mer.get('tempo') else ''
        serie = mer.get('serie')
        if serie:
            rot = [v.mes_rotulo(x) for x in serie['meses']]
            d['g_serie'] = v.linha_area(rot, [('Mediana de cada mês', serie['mensal'], v.CLARO, False), ('Mediana dos 12 meses', serie['m12'], v.AZUL, False)],
                                        w=640, h=92, passo_rotulo=3, fmt=lambda x: 'R$ ' + num(x), zero=False)
        mm = 24 + _mm_leitura(d.get('frases')) + (55 if d.get('g_serie') else 0) + (20 + 5.2 * len(st) if d.get('g_setores_adm') else 0) + (62 if d.get('g_faixas') or d.get('g_tempo') else 0)
        if mm >= PREENCHIMENTO_MINIMO:
            ctx['mercado'] = d
        else:
            n -= 1
    if oc:
        d = dict(oc)
        d['n'] = n
        n += 1
        d['f_fim'] = extenso(oc['janela'][1]) if oc.get('janela') else None
        d['g_grupos'] = v.barras_div([(_curto_setor(r), x) for r, x in oc['grupos']], w=360, linha=21, ml=195) if oc.get('grupos') else ''
        d['g_idade'] = v.barras_h([(r, x) for r, x in oc['idade']], w=360, linha=21, ml=75, fmt=pc, cor=v.AZUL) if oc.get('idade') else ''
        d['g_escolaridade'] = v.barras_h([(r, x) for r, x in oc['escolaridade']], w=360, linha=23, ml=140, fmt=pc, cor=v.AZUL2) if oc.get('escolaridade') else ''
        linhas = oc.get('ocupacoes') or []
        fmt = lambda x: {'nome': _curto_setor(x['nome']), 'adm': num(x['adm']), 'saldo': sinal(x['saldo']), 'sal': reais(x['sal']) if x.get('sal') else '–',
                         'neg': x['saldo'] < 0}
        d['mais_admitem'] = [fmt(x) for x in sorted(linhas, key=lambda x: -x['adm'])[:8]]
        d['mais_perdem'] = [fmt(x) for x in sorted(linhas, key=lambda x: x['saldo'])[:10] if x['saldo'] < 0][:5]
        mm = (55 if d.get('g_grupos') or d.get('g_idade') else 0) + (18 + 5.6 * len(d['mais_admitem']) if d['mais_admitem'] else 0) \
            + (18 + 5.6 * len(d['mais_perdem']) if d['mais_perdem'] else 0) + 48
        if mm >= PREENCHIMENTO_MINIMO:
            ctx['ocup'] = d
        else:
            n -= 1
    if cmp_:
        d = dict(cmp_)
        d['n'] = n
        n += 1
        nomes = {'poa': 'Porto Alegre', 'rs': 'Rio Grande do Sul', 'br': 'Brasil'}
        pm = lambda x: ('+' if x >= 0 else '−') + _f1(abs(x)) + '%'
        d['g_12m'] = v.barras_div([(nomes[k], cmp_['m12'][k]) for k in ('poa', 'rs', 'br') if cmp_['m12'].get(k) is not None], w=360, linha=26, ml=120, fmt=pm)
        d['g_mes'] = v.barras_div([(nomes[k], cmp_['mes'][k]) for k in ('poa', 'rs', 'br') if cmp_['mes'].get(k) is not None], w=360, linha=26, ml=120, fmt=pm)
        ac = cmp_.get('acumulado') or {}
        if ac:
            rot = [v.mes_rotulo(x) for x in cmp_['meses']]
            d['g_acumulado'] = v.linha_area(rot, [(nomes[k], ac[k], cor, False) for k, cor in (('poa', v.AZUL), ('rs', v.VERDE), ('br', v.CINZA)) if k in ac],
                                            w=640, h=150, passo_rotulo=2, fmt=lambda x: f'{x:.1f}'.replace('.', ',') + '%')
        d['_mm'] = 38 + (52 if d.get('g_acumulado') else 0) + _mm_leitura(cmp_.get('frases'))
        ctx['comp'] = d
    if sv:
        d = dict(sv)
        d['g_coortes'] = v.barras([str(c) for c, _ in sv['coortes']],
                                  [(f'{k} {"ano" if k == 1 else "anos"}', [t[i] for _, t in sv['coortes']], cor)
                                   for i, (k, cor) in enumerate(zip(sv['horizontes'], (v.CLARO, v.AZUL2, v.AZUL, v.TINTA)))], w=360, h=190)
        st = sv.get('setores') or []
        if len(st) > 10:
            st = st[:5] + st[-5:]
        d['g_setores'] = v.barras_h([(_curto_setor(x['nome'], 28), x['taxa']) for x in st], w=360, linha=21, ml=200, fmt=pc, cor=v.AZUL2)
        d['horizontes_rot'] = [(f'{k} {"ano" if k == 1 else "anos"}', cor) for k, cor in zip(sv['horizontes'], (v.CLARO, v.AZUL2, v.AZUL, v.TINTA))]
        ctx['sobrev'] = d
        if ctx['comp'] is None:
            ctx['comp'] = {'n': n, 'so_sobrev': True, '_mm': 0}
            n += 1
        ctx['comp']['_mm'] += 70 + _mm_leitura(sv.get('frases'))
    if ctx['comp'] is not None and ctx['comp'].pop('_mm') < PREENCHIMENTO_MINIMO:
        ctx['comp'], ctx['sobrev'] = None, None
        n -= 1
    emp = cid.get('empresas_mei')
    if emp:
        d = dict(emp)
        d['n'] = n
        n += 1
        rot = [v.mes_rotulo(x) for x in emp['meses']]
        d['g_ab'] = v.barras(rot, [('Demais empresas', emp['ab_demais'], v.AZUL2), ('MEI', emp['ab_mei'], v.VERDE), ('Encerramentos', emp['enc'], v.VERM)],
                             w=640, h=190, passo_rotulo=3)
        at = emp.get('ativas')
        d['g_ativas'] = v.barras([str(a) for a in at['anos']], [('MEI', at['mei'], v.VERDE), ('Demais empresas', at['demais'], v.AZUL2)], w=360, h=190, passo_rotulo=1) if at else ''
        sv = emp.get('sv3')
        d['g_sv'] = v.barras([str(x[0]) for x in sv['coortes']], [('MEI', [x[1] for x in sv['coortes']], v.VERDE), ('Demais empresas', [x[2] for x in sv['coortes']], v.AZUL2)],
                             w=360, h=190) if sv else ''
        a, mm = emp.get('a12') or {}, emp['mes']
        d['k'] = [(num(mm['demais']) if mm['demais'] is not None else '–', 'empresas de outros tipos abertas no mês'),
                  (num(mm['mei']) if mm['mei'] is not None else '–', 'MEI abertos no mês'),
                  (_f1(sv['mei']) + '%' if sv and sv['mei'] is not None else '–', 'dos MEI abertos desde ' + str(sv['primeira']) + ' seguiam ativos em 3 anos' if sv else 'sobrevivência dos MEI em 3 anos'),
                  (_f1(sv['demais']) + '%' if sv and sv['demais'] is not None else '–', 'das demais empresas seguiam ativas em 3 anos')]
        mm = 24 + 62 + (62 if d.get('g_ativas') or d.get('g_sv') else 0) + _mm_leitura(d.get('frases'))
        if mm >= PREENCHIMENTO_MINIMO:
            ctx['emp'] = d
        else:
            n -= 1
    ctx['n_bairros'] = n
    return ctx
