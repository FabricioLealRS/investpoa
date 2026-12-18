"""Visão do negócio no boletim: para até cinco atividades (subclasses da CNAE) que a pessoa escolhe, um documento à parte com a
cidade inteira (mapas, números, série do grupo) e a lista bairro a bairro.

Não tem aprovação própria: aparece para cada edição mensal que a gestão publicou. Só dados agregados; as contagens incluem MEI e dizem isso.
Definições descritivas: mesma atividade = mesma subclasse; parecidas = mesmo grupo (3 primeiros dígitos). Nada aqui indica onde abrir."""
import unicodedata

from . import boletim_visual as v
from . import models as m
from . import payloads
from .boletim import num, sinal

MAXIMO = 5
POP_MINIMA = 2000   # abaixo disso, "por mil moradores" oscila demais e o bairro fica sem cor no mapa de proporção
POR_COLUNA = 48
CORES = ['#e6effe', '#b7ccfc', '#7aa0e6', '#3866ae', '#0027a2']

# Como o empreendedor chama o negócio → subclasses da CNAE que o descrevem.
APELIDOS = {
    'salão de beleza': ['9602501', '9602502'], 'cabeleireiro': ['9602501'], 'barbearia': ['9602501'], 'manicure': ['9602501'],
    'estética': ['9602502'], 'academia': ['9313100'], 'restaurante': ['5611201'], 'lanchonete': ['5611203'], 'bar': ['5611204'],
    'padaria': ['4721102', '4721101'], 'mercadinho': ['4712100'], 'minimercado': ['4712100'], 'farmácia': ['4771701', '4771702'],
    'pet shop': ['4789004'], 'veterinária': ['7500100'], 'oficina mecânica': ['4520001'], 'dentista': ['8630504'],
    'consultório odontológico': ['8630504'], 'lavanderia': ['9601701'], 'açougue': ['4722901'], 'loja de roupas': ['4781400'],
    'cosméticos': ['4772500'], 'marmitaria': ['5620104'], 'creche': ['8511200'], 'assistência técnica de informática': ['9511800'],
}


def _sem_acento(t):
    return unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().casefold()


def _virgula(x, casas=1):
    return f'{x:.{casas}f}'.replace('.', ',')


def _reais(x):
    return 'R$ ' + f'{x:,.0f}'.replace(',', '.')


def buscar(q, limite=12):
    """Atividades que casam com o texto digitado (apelido do negócio, descrição ou código): [(código, descrição, apelido)]."""
    q = _sem_acento((q or '').strip())
    if len(q) < 2:
        return []
    ativ = dict(m.Atividade.objects.filter(codigo__regex=r'^.{7}$').values_list('codigo', 'descricao'))
    achados, vistos = [], set()

    def somar(cod, rotulo):
        if cod in ativ and cod not in vistos:
            vistos.add(cod)
            achados.append((cod, ativ[cod], rotulo))

    for apelido, codigos in APELIDOS.items():
        if q in _sem_acento(apelido):
            for cod in codigos:
                somar(cod, apelido.capitalize())
    so_digitos = ''.join(ch for ch in q if ch.isdigit())
    for cod, desc in ativ.items():
        if q in _sem_acento(desc) or (so_digitos and cod.startswith(so_digitos)):
            somar(cod, '')
    return achados[:limite]


def _sobrev(sv, horizontes, k):
    """% das empresas abertas que seguiam ativas k anos depois (só com 20 empresas ou mais)."""
    if not sv or k not in horizontes:
        return None
    i = horizontes.index(k)
    n = sv['0'][2 * i] + sv['1'][2 * i]
    ok = sv['0'][2 * i + 1] + sv['1'][2 * i + 1]
    return 100 * ok / n if n >= 20 else None


def _faixas(valores):
    """[(limite superior, cor, limite inferior)] pelos quantis dos valores positivos."""
    pos = sorted(x for x in valores if x and x > 0)
    if not pos:
        return []
    k = min(len(CORES), len(set(pos)))
    cores = CORES[len(CORES) - k:]
    out, ant = [], 0
    for i in range(1, k + 1):
        lim = pos[round(i * len(pos) / k) - 1]
        if lim > ant:
            out.append((lim, cores[len(out)] if len(out) < len(cores) else cores[-1], ant))
            ant = lim
    return out


def mapa_calor(valores, fmt, sem_info=()):
    """Mapa dos bairros em tons de azul pelos quantis de `valores` {código: número}. Sem empresa = cinza clarinho; sem informação = cinza.
    Devolve (svg, legenda [(cor, rótulo)])."""
    caminhos, (W, H) = v._contornos()
    faixas = _faixas(list(valores.values()))

    def cor(cod):
        x = valores.get(cod)
        if cod in sem_info or x is None:
            return '#cfd5e0'
        if x <= 0:
            return '#f1f4fa'
        return next((c for lim, c, _ in faixas if x <= lim), faixas[-1][1])

    paths = ''.join(f'<path d="{d}" fill="{cor(c)}" stroke="#fff" stroke-width="1.3"/>' for c, d in caminhos.items())
    svg = f'<svg class="mapa-calor" viewBox="0 0 {W:.0f} {H:.0f}" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">{paths}</svg>'
    legenda = [('#f1f4fa', 'nenhuma')]
    for lim, c, ant in faixas:
        legenda.append((c, f'até {fmt(lim)}' if ant == 0 else f'mais de {fmt(ant)} até {fmt(lim)}'))
    if sem_info:
        legenda.append(('#cfd5e0', 'sem informação'))
    return svg, legenda


def _um(atividade, bairros, S):
    """Tudo de um negócio: números da cidade, mapas, listas, série do grupo e o bairro a bairro."""
    cod3 = atividade.codigo[:3]
    mesma = dict(m.EmpresasBairroAtividade.objects.filter(atividade=atividade).values_list('bairro__codigo', 'ativas'))
    grupo_tot = {}
    for bc, n in m.EmpresasBairroAtividade.objects.filter(atividade__codigo__startswith=cod3).values_list('bairro__codigo', 'ativas'):
        grupo_tot[bc] = grupo_tot.get(bc, 0) + n
    linhas = []
    for b in bairros:
        n, pop = mesma.get(b.codigo, 0), b.populacao
        mil = 1000 * n / pop if pop and pop >= POP_MINIMA else None
        linhas.append({'codigo': b.codigo, 'nome': b.nome, 'n': n, 'parecidas': grupo_tot.get(b.codigo, 0) - n,
                       'pop': pop, 'mil': mil, 'renda': b.renda_media,
                       'f_n': num(n), 'f_mil': _virgula(mil) if mil is not None else '–', 'f_pop': num(pop) if pop else '–'})
    total = sum(x['n'] for x in linhas)
    pop_total = sum(b.populacao or 0 for b in bairros)
    com = [x for x in linhas if x['n']]
    com_pop = [x for x in linhas if x['mil'] is not None]
    nomes = payloads._nomes_grupos()
    g = S['grupos'].get(cod3)
    r = {'codigo': atividade.codigo, 'descricao': atividade.descricao, 'grupo': cod3, 'grupo_nome': (nomes.get(cod3) or {}).get('nome'),
         'total': total, 'f_total': num(total), 'f_mil': _virgula(1000 * total / pop_total) if pop_total else '–',
         'n_bairros': len(com), 'n_total_bairros': len(linhas), 'f_parecidas': num(sum(grupo_tot.values()) - total),
         'mais': sorted(com, key=lambda x: -x['n'])[:5],
         'mais_mil': sorted(com_pop, key=lambda x: -x['mil'])[:5],
         'menos_mil': sorted(com_pop, key=lambda x: (x['mil'], -(x['pop'] or 0)))[:5]}
    r['mapa_n'], r['leg_n'] = mapa_calor({x['codigo']: x['n'] for x in linhas}, num)
    sem_pop = {x['codigo'] for x in linhas if x['mil'] is None}
    r['mapa_mil'], r['leg_mil'] = mapa_calor({x['codigo']: x['mil'] for x in linhas}, _virgula, sem_info=sem_pop)
    # Série do grupo (3 dígitos): é o que a base guarda por ano; vale para a atividade e as parecidas.
    r['serie'] = False
    if g:
        anos, ano_p = S['anos'], (int(S['competencia'][:4]) if int(S['competencia'][5:7]) < 12 else None)
        fechados = [i for i, a in enumerate(anos) if a != ano_p]
        ab = [g['ab'][i] for i in fechados]
        enc = [g['enc'][i] for i in fechados]
        rot = [str(anos[i]) for i in fechados]
        r['g_est'] = v.linha_area([str(a) for a in anos], [('Empresas ativas', g['est'], v.AZUL, True)], w=360, h=170, passo_rotulo=1)
        r['g_fluxo'] = v.barras(rot, [('Aberturas', ab, v.AZUL2), ('Encerramentos', enc, v.VERM)], w=360, h=170, passo_rotulo=1)
        sv3 = _sobrev(g.get('sv'), S['horizontes'], 3)
        caged, rais = g.get('caged'), g.get('rais')
        ultimos = ab[-3:]
        r['serie'] = True
        r['kpis_grupo'] = [
            (num(g['est'][-1]), f'empresas ativas no grupo {cod3}, atividade e parecidas (inclui MEI)'),
            (num(sum(ultimos) / len(ultimos)) if ultimos else '–', f'aberturas por ano no grupo, em média ({rot[-len(ultimos)]} a {rot[-1]})' if ultimos else 'aberturas por ano'),
            (f'{round(sv3)} de 100' if sv3 is not None else '–', 'seguiam ativas 3 anos depois de abrir (grupo, inclui MEI)'),
            (_virgula(g['idade_media']) + ' anos' if g.get('idade_media') is not None else '–', 'idade média das empresas ativas do grupo'),
            (num(rais[0]) if rais and rais[0] is not None else '–', f'empregos formais no grupo (RAIS {S.get("ano_rais")})'),
            (_reais(rais[3]) if rais and len(rais) > 3 and rais[3] else '–', 'remuneração mediana mensal desses empregos'),
            (sinal(caged[0] - caged[1]) if caged else '–', f'saldo de empregos com carteira em 12 meses até {S["caged_periodo"][1][5:]}/{S["caged_periodo"][1][:4]}'),
            (_reais(caged[2]) if caged and len(caged) > 2 and caged[2] else '–', 'salário mediano de admissão (12 meses)'),
        ]
    maior = max((x['n'] for x in linhas), default=0) or 1
    for x in linhas:
        x['largura'] = round(100 * x['n'] / maior)
    colunas = [linhas[i:i + POR_COLUNA] for i in range(0, len(linhas), POR_COLUNA)]
    r['folhas_bairros'] = [{'colunas': colunas[i:i + 2]} for i in range(0, len(colunas), 2)]
    r['frases'] = _frases(r)
    return r


def _frases(r):
    if not r['total']:
        return ['O cadastro de CNPJ não tem empresa ativa com esta atividade principal em Porto Alegre.']
    f = [f'Porto Alegre tem {r["f_total"]} empresas ativas com a atividade principal “{r["descricao"]}” (inclui MEI), '
         f'em {r["n_bairros"]} dos {r["n_total_bairros"]} bairros: cerca de {r["f_mil"]} para cada mil moradores.']
    if r['mais']:
        f.append('Onde há mais empresas dessa atividade: ' + ', '.join(f'{x["nome"]} ({x["f_n"]})' for x in r['mais'][:3]) + '.')
    if r['mais_mil'] and r['menos_mil']:
        a, b = r['menos_mil'][0], r['mais_mil'][0]
        f.append(f'Por mil moradores (bairros com {num(POP_MINIMA)} moradores ou mais), a proporção vai de {a["f_mil"]} em {a["nome"]} a {b["f_mil"]} em {b["nome"]}.')
    f.append('É um retrato do bairro inteiro pelo cadastro de CNPJ: não avalia ruas ou pontos, não considera quem atende de outros bairros '
             'nem indica onde abrir. Muitas empresas num bairro pode significar demanda comprovada ou concorrência: quem decide é você.')
    return f


def contexto(codigos):
    """Contexto da página da visão do negócio, para até cinco atividades (a ordem escolhida é mantida)."""
    codigos = list(dict.fromkeys(codigos))[:MAXIMO]
    atividades = {a.codigo: a for a in m.Atividade.objects.filter(codigo__in=codigos)}
    bairros = sorted(m.Bairro.objects.all(), key=lambda b: _sem_acento(b.nome))
    S = payloads.dados_setores()
    negocios = [_um(atividades[c], bairros, S) for c in codigos if c in atividades]
    return {'negocios': negocios, 'mapa_capa': v.capa(), 'ano_parcial': int(S['competencia'][:4]) if int(S['competencia'][5:7]) < 12 else None,
            'competencia': S['competencia']}
