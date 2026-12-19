"""Blocos de salário, ocupações, comparação com o RS e o Brasil e sobrevivência das empresas do boletim de conjuntura.

Só dados agregados da cidade, lidos do que já está na base (RAIS, Novo CAGED, cadastro de CNPJ). Cada bloco guarda o período da fonte:
a RAIS é do ano-base; salário de admissão e ocupações são a janela de 12 meses do CAGED e só entram na edição cuja janela termina no mês
dela (senão seriam números de outra data). Dado ausente fica None ("sem informação"), nunca zero. Contagens de empresas incluem MEI e dizem isso."""
from . import models as m

GRANDES_GRUPOS = {
    '0': 'Forças armadas', '1': 'Dirigentes e gerentes', '2': 'Profissionais, ciências e artes', '3': 'Técnicos de nível médio',
    '4': 'Serviços administrativos', '5': 'Serviços e comércio', '6': 'Agropecuária e pesca', '7': 'Produção industrial',
    '8': 'Indústria de processo contínuo', '9': 'Reparação e manutenção',
}
MIN_ADMISSOES = 100   # setor ou ocupação com menos admissões na janela fica de fora: a mediana oscilaria demais
MIN_ACOMPANHADAS = 30  # sobrevivência: mínimo de empresas acompanhadas, como nas telas


def _pct(parte, total):
    return round(100 * parte / total, 1) if parte is not None and total else None


def _reais(v):
    return 'R$ ' + f'{v:,.0f}'.replace(',', '.')


def _virgula(x, casas=1):
    return f'{x:.{casas}f}'.replace('.', ',')


MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def _mes(ym):
    a, mm = ym.split('-')
    return f'{MESES[int(mm) - 1]} de {a}'


def _milhar(v):
    return f'{v:,}'.replace(',', '.')


def _agrupar_escolaridade(linhas):
    """Escolaridade em quatro níveis: até o fundamental, médio, superior e mestrado ou doutorado."""
    grupos = [['Até o fundamental', 0], ['Médio', 0], ['Superior', 0], ['Mestrado ou doutorado', 0]]
    for rotulo, v in linhas:
        if rotulo.startswith(('Analfabeto', 'Fundamental')):
            grupos[0][1] += v
        elif rotulo.startswith('Médio'):
            grupos[1][1] += v
        elif rotulo.startswith('Superior'):
            grupos[2][1] += v
        elif rotulo in ('Mestrado', 'Doutorado'):
            grupos[3][1] += v
    total = sum(v for _, v in grupos)
    return [[r, _pct(v, total)] for r, v in grupos] if total else []


def _meses_da_janela(E, mes, inicio):
    nomes = [x[0] for x in (E.get('caged') or {}).get('meses', [])]
    return [x for x in nomes if inicio <= x <= mes]


def mercado(E, J, mes):
    """Salários da cidade: salário de admissão (CAGED, janela de 12 meses até `mes`), remuneração de quem está empregado (RAIS), faixas,
    tempo de emprego, por setor e a linha do tempo da mediana de admissão."""
    r = E.get('remuneracao') or {}
    priv = r.get('resumo_privado') or {}
    jan = (J.get('janelas') or {}).get(mes)
    faixas = r.get('faixas_sm') or []
    total = sum(v for _, v in faixas)
    sexo = {x[0]: x[2] for x in (r.get('por_sexo') or []) if len(x) > 2}
    out = {
        'ano_rais': E.get('ano_rais'),
        'janela': [jan['inicio'], mes] if jan else None,
        'adm_cidade': jan.get('salario_cidade') if jan else None,
        'mediana': priv.get('p50'), 'media': priv.get('media'), 'p10': priv.get('p10'), 'p90': priv.get('p90'), 'gini': priv.get('gini'),
        'faixas': [[rot, _pct(v, total)] for rot, v in faixas] if total else [],
        'ate2sm': _pct(sum(v for _, v in faixas[:2]), total) if total else None,
        'tempo': [[rot, v] for rot, v in (r.get('por_tempo') or [])],
        'mediana_homens': sexo.get('Homens'), 'mediana_mulheres': sexo.get('Mulheres'),
        'setores': [], 'serie': None,
    }
    if jan:
        mediana_setor = {x[0]: x[4] for x in (r.get('por_setor') or []) if len(x) > 4}
        nomes_setor = {x[0]: x[1] for x in (E.get('vinculos_setor') or [])}
        mensal = (E.get('caged') or {}).get('setores_mensal') or {}
        janela_meses = _meses_da_janela(E, mes, jan['inicio'])
        for letra, sal in (jan.get('salario_secao') or {}).items():
            admissoes = sum((mensal.get(letra, {}).get(x) or [0])[0] for x in janela_meses)
            if letra in nomes_setor and admissoes >= MIN_ADMISSOES:
                out['setores'].append({'letra': letra, 'nome': nomes_setor[letra], 'adm': sal, 'rais': mediana_setor.get(letra), 'n': admissoes})
        out['setores'].sort(key=lambda x: -x['adm'])
    mensal_sal = J.get('salario_mensal') or {}
    meses = [x for x in sorted(mensal_sal) if x <= mes][-24:]
    if len(meses) >= 3 and any(mensal_sal[x] is not None for x in meses):
        out['serie'] = {'meses': meses, 'mensal': [mensal_sal[x] for x in meses],
                        'm12': [((J.get('janelas') or {}).get(x) or {}).get('salario_cidade') for x in meses]}
    if not out['mediana'] and out['adm_cidade'] is None:
        return None
    out['frases'] = _frases_mercado(out)
    return out


def _frases_mercado(d):
    f = []
    if d['adm_cidade'] is not None and d['mediana']:
        razao = _pct(d['adm_cidade'], d['mediana'])
        f.append(f'Quem foi contratado com carteira nos 12 meses até {_mes(d["janela"][1])} recebeu, como valor mediano, {_reais(d["adm_cidade"])} no primeiro mês. '
                 f'Entre quem já está empregado no setor privado, a mediana é {_reais(d["mediana"])} (RAIS {d["ano_rais"]}): o salário de entrada equivale a {_virgula(razao, 0)}% disso.')
    elif d['mediana']:
        f.append(f'A remuneração mediana de quem tem carteira no setor privado é {_reais(d["mediana"])} (RAIS {d["ano_rais"]}).')
    if d['p10'] and d['p90']:
        gini = f' (Gini {_virgula(d["gini"], 2)})' if d['gini'] is not None else ''
        f.append(f'Dez por cento dos vínculos ganham até {_reais(d["p10"])} e outros dez por cento ganham {_reais(d["p90"])} ou mais: {_virgula(d["p90"] / d["p10"])} vezes o valor de baixo{gini}.')
    if d['ate2sm'] is not None:
        f.append(f'{_virgula(d["ate2sm"])}% dos vínculos formais pagam até 2 salários mínimos (todos os vínculos, inclusive a administração pública).')
    if d['mediana_homens'] and d['mediana_mulheres']:
        f.append(f'A remuneração mediana das mulheres é {_reais(d["mediana_mulheres"])} e a dos homens, {_reais(d["mediana_homens"])}: '
                 f'{_virgula(_pct(d["mediana_mulheres"], d["mediana_homens"]), 0)}% do valor deles (RAIS {d["ano_rais"]}).')
    return f


def ocupacoes(E, J, mes):
    """Ocupações (CBO, pelo nome) da janela de 12 meses do CAGED até `mes`; perfil de quem tem vínculo formal (RAIS)."""
    jan = (J.get('janelas') or {}).get(mes)
    perfil = E.get('perfil') or {}
    nomes = (jan or {}).get('nomes') or {}
    out = {'janela': [jan['inicio'], mes] if jan else None, 'ano_rais': E.get('ano_rais'), 'ocupacoes': [], 'grupos': []}
    if jan:
        for x in jan.get('ocupacoes') or []:
            cbo, adm, des = x[0], x[1], x[2]
            if adm >= MIN_ADMISSOES:
                out['ocupacoes'].append({'nome': nomes.get(cbo) or f'Ocupação sem nome no dicionário (CBO {cbo})', 'adm': adm, 'des': des, 'saldo': adm - des,
                                         'sal': x[3] if len(x) > 3 else None})
        for g, (a, d) in sorted((jan.get('grandes_grupos') or {}).items()):
            if g in GRANDES_GRUPOS:
                out['grupos'].append([GRANDES_GRUPOS[g], a - d])
    faixa = perfil.get('faixa_etaria') or []
    total = sum(v for _, v in faixa)
    out['idade'] = [[r, _pct(v, total)] for r, v in faixa if _pct(v, total) is not None and _pct(v, total) >= 0.5] if total else []
    out['escolaridade'] = _agrupar_escolaridade(perfil.get('escolaridade') or [])
    sexo = perfil.get('sexo') or []
    ts = sum(v for _, v in sexo)
    out['sexo'] = [[r, _pct(v, ts)] for r, v in sexo] if ts else []
    tempo = perfil.get('tempo_emprego') or []
    tt = sum(v for _, v in tempo)
    out['ate1ano'] = _pct(sum(v for _, v in tempo[:3]), tt) if tt else None
    if not (out['ocupacoes'] or out['idade']):
        return None
    out['frases'] = _frases_ocupacoes(out)
    return out


def _frases_ocupacoes(d):
    f = []
    por_adm = sorted(d['ocupacoes'], key=lambda x: -x['adm'])[:3]
    if por_adm:
        f.append('Ocupações que mais admitiram: ' + '; '.join(f'{x["nome"].lower()} ({_milhar(x["adm"])})' for x in por_adm) + '.')
    pos = sorted(d['ocupacoes'], key=lambda x: -x['saldo'])
    if pos and pos[0]['saldo'] > 0:
        f.append(f'Maior saldo: {pos[0]["nome"].lower()} (+{_milhar(pos[0]["saldo"])}).')
    if pos and pos[-1]['saldo'] < 0:
        f.append(f'Maior perda: {pos[-1]["nome"].lower()} (−{_milhar(abs(pos[-1]["saldo"]))}).')
    if d['ate1ano'] is not None:
        f.append(f'{_virgula(d["ate1ano"])}% dos vínculos formais têm menos de 1 ano de casa (RAIS {d["ano_rais"]}).')
    return f


def comparacao(E, mes):
    """Saldo de empregos de Porto Alegre, do RS e do Brasil, em % do emprego formal de cada um (estoque da RAIS)."""
    c = E.get('comparacao') or {}
    meses = c.get('meses') or []
    est = c.get('estoque') or {}
    if mes not in meses:
        return None
    u = meses.index(mes)
    out = {'ano_estoque': est.get('ano'), 'mes': {}, 'm12': {}, 'saldo12': {}}
    for chave in ('poa', 'rs', 'br'):
        serie, e = c.get(chave), est.get(chave)
        if not serie or not e:
            continue
        out['mes'][chave] = _pct(serie[u], e) if serie[u] is not None else None
        if u >= 11 and all(x is not None for x in serie[u - 11:u + 1]):
            s = sum(serie[u - 11:u + 1])
            out['saldo12'][chave] = s
            out['m12'][chave] = _pct(s, e)
    if not out['m12']:
        return None
    out['acumulado'] = {}
    for chave in ('poa', 'rs', 'br'):
        serie, e = c.get(chave), est.get(chave)
        if serie and e and all(x is not None for x in serie[u - 11:u + 1]):
            acc, linha = 0, []
            for x in serie[u - 11:u + 1]:
                acc += x
                linha.append(round(100 * acc / e, 2))
            out['acumulado'][chave] = linha
    out['meses'] = meses[u - 11:u + 1]
    out['frases'] = _frases_comparacao(out)
    return out


def _frases_comparacao(d):
    f = []
    p, rs, br = (d['m12'].get(k) for k in ('poa', 'rs', 'br'))
    if p is not None and rs is not None and br is not None:
        sinal = lambda v: ('+' if v >= 0 else '−') + _virgula(abs(v))
        f.append(f'Nos 12 meses até o mês da edição, o emprego com carteira variou {sinal(p)}% em Porto Alegre, {sinal(rs)}% no Rio Grande do Sul e {sinal(br)}% no Brasil '
                 f'(saldo do Novo CAGED sobre o emprego formal da RAIS {d["ano_estoque"]}).')
        if p > br and p > rs:
            f.append('Porto Alegre cresceu mais que o estado e que o país.')
        elif p < br and p < rs:
            f.append('Porto Alegre cresceu menos que o estado e que o país.')
        else:
            f.append('Porto Alegre ficou entre o resultado do estado e o do país.')
    return f


def sobrevivencia(T):
    """De cada 100 empresas abertas em um ano (coorte), quantas seguiam ativas 1, 2, 3 e 5 anos depois. Inclui MEI."""
    S = T.get('sobrevivencia') or {}
    linhas, horizontes = S.get('linhas') or [], S.get('horizontes') or []
    if not linhas or not horizontes:
        return None

    def col(k):
        return 3 + 2 * horizontes.index(k)

    def taxa(filtro, k):
        n = v = 0
        for ln in linhas:
            if filtro(ln):
                n += ln[col(k)]
                v += ln[col(k) + 1]
        return (round(100 * v / n, 1), n) if n >= MIN_ACOMPANHADAS else (None, n)

    coortes = sorted({ln[0] for ln in linhas})
    por_coorte = []
    for c in coortes:
        t = [taxa(lambda ln, c=c: ln[0] == c, k)[0] for k in horizontes]
        if any(x is not None for x in t):
            por_coorte.append([c, t])
    if not por_coorte:
        return None
    nomes = {s.letra: s.nome for s in m.Secao.objects.all()}
    k3 = 3 if 3 in horizontes else horizontes[0]
    setores = []
    for letra, nome in nomes.items():
        t, n = taxa(lambda ln, letra=letra: ln[1] == letra, k3)
        if t is not None:
            setores.append({'nome': nome, 'taxa': t, 'n': n})
    setores.sort(key=lambda x: -x['taxa'])
    geral, n_geral = taxa(lambda ln: True, k3)
    out = {'horizontes': horizontes, 'coortes': por_coorte, 'setores': setores, 'horizonte_setor': k3, 'geral': geral, 'n_geral': n_geral,
           'competencia': T.get('competencia'), 'primeira_coorte': coortes[0], 'frases': []}
    if geral is not None:
        out['frases'].append(f'De cada 100 empresas abertas desde {coortes[0]} (inclui MEI), {_virgula(geral, 0)} seguiam ativas {k3} anos depois, entre as coortes que já completaram esse prazo.')
    if len(setores) >= 2:
        out['frases'].append(f'A maior taxa em {k3} anos é a de {setores[0]["nome"].lower()} ({_virgula(setores[0]["taxa"], 0)}%) e a menor, a de {setores[-1]["nome"].lower()} ({_virgula(setores[-1]["taxa"], 0)}%).')
    out['frases'].append('Saídas administrativas da Receita contam como fechamento, então a taxa é um piso. Empresas paradas, mas ainda ativas no cadastro, contam como sobreviventes.')
    return out


def extras_bairro(E, cod, vinculos, estabelecimentos, privados, populacao):
    """Indicadores de emprego de um bairro além dos já mostrados; None onde não há informação."""
    massa = ((E.get('massa_salarial') or {}).get('bairros') or {}).get(cod)
    return {
        'emp_por_100': round(100 * vinculos / populacao, 1) if vinculos and populacao else None,
        'pct_publico': round(100 * (1 - privados / vinculos), 1) if vinculos and privados is not None else None,
        'vinculos_por_estab': round(vinculos / estabelecimentos, 1) if vinculos and estabelecimentos else None,
        'massa': round(sum(massa.values())) if massa else None,
        'estabelecimentos': estabelecimentos,
    }


def empresas(T, mes):
    """Empresas abertas e ativas com o MEI separado das demais, e a sobrevivência de cada grupo. A Receita informa o MEI nas aberturas, nas empresas
    ativas e na coorte de sobrevivência; os encerramentos não vêm separados, então ficam só no total."""
    M = T.get('mensal') or {}
    meses = M.get('meses') or []
    if mes not in meses or not M.get('mei_ab') or not M.get('ab'):
        return None
    u = meses.index(mes)
    ab, mei = M['ab'], M['mei_ab']
    rec = [x for x in range(max(0, u - 23), u + 1)]
    out = {
        'meses': [meses[i] for i in rec],
        'ab_demais': [ab[i] - mei[i] if ab[i] is not None and mei[i] is not None else None for i in rec],
        'ab_mei': [mei[i] for i in rec],
        'enc': [M['sai_enc'][i] if M.get('sai_enc') else None for i in rec],
        'mes': {'mei': mei[u], 'demais': ab[u] - mei[u] if ab[u] is not None and mei[u] is not None else None},
    }
    if u >= 11 and all(x is not None for x in ab[u - 11:u + 1]) and all(x is not None for x in mei[u - 11:u + 1]):
        a12, m12 = sum(ab[u - 11:u + 1]), sum(mei[u - 11:u + 1])
        out['a12'] = {'mei': m12, 'demais': a12 - m12, 'pct_mei': _pct(m12, a12)}
    # Empresas ativas por ano (bairros com endereço identificado), no fim de cada ano; o último ano é o da edição do cadastro.
    anos = T.get('anos') or []
    tot, mei_at = [0] * len(anos), [0] * len(anos)
    for b in T.get('bairros') or []:
        for i in range(len(anos)):
            if i < len(b.get('est') or []) and i < len(b.get('mei') or []) and b['est'][i] is not None and b['mei'][i] is not None:
                tot[i] += b['est'][i]
                mei_at[i] += b['mei'][i]
    if any(tot):
        out['ativas'] = {'anos': anos, 'mei': mei_at, 'demais': [t - x for t, x in zip(tot, mei_at)], 'pct_mei': [_pct(x, t) for x, t in zip(mei_at, tot)]}
    S = T.get('sobrevivencia') or {}
    linhas, horizontes = S.get('linhas') or [], S.get('horizontes') or []
    if linhas and horizontes and 3 in horizontes:
        def taxa(coorte, mei_flag):
            c = 3 + 2 * horizontes.index(3)
            n = v = 0
            for ln in linhas:
                if (coorte is None or ln[0] == coorte) and int(ln[2]) == mei_flag:
                    n += ln[c]
                    v += ln[c + 1]
            return (round(100 * v / n, 1), n) if n >= MIN_ACOMPANHADAS else (None, n)
        coortes = sorted({ln[0] for ln in linhas})
        sv = [[c, taxa(c, 1)[0], taxa(c, 0)[0]] for c in coortes]
        sv = [x for x in sv if x[1] is not None or x[2] is not None]
        if sv:
            out['sv3'] = {'coortes': sv, 'mei': taxa(None, 1)[0], 'demais': taxa(None, 0)[0], 'primeira': coortes[0]}
    out['frases'] = _frases_empresas(out, mes)
    return out


def _frases_empresas(d, mes):
    f = []
    mm = d['mes']
    if mm['demais'] is not None and mm['mei'] is not None:
        f.append(f'No mês da edição abriram {_milhar(mm["mei"])} MEI e {_milhar(mm["demais"])} empresas de outros tipos (o cadastro da Receita separa o MEI na abertura).')
    a = d.get('a12')
    if a:
        f.append(f'Nos 12 meses até o mês da edição, {_virgula(a["pct_mei"], 0)}% das aberturas foram de MEI ({_milhar(a["mei"])}), contra {_milhar(a["demais"])} de outros tipos.')
    at = d.get('ativas')
    if at and at['pct_mei'] and at['pct_mei'][-1] is not None:
        f.append(f'Entre as empresas ativas com bairro identificado, {_virgula(at["pct_mei"][-1], 0)}% são MEI.')
    sv = d.get('sv3')
    if sv and sv['mei'] is not None and sv['demais'] is not None:
        f.append(f'Das empresas abertas desde {sv["primeira"]}, seguiam ativas 3 anos depois {_virgula(sv["mei"], 0)} de cada 100 MEI e {_virgula(sv["demais"], 0)} de cada 100 empresas de outros tipos. '
                 'Saída administrativa conta como fechamento, então é um piso. O MEI pode deixar de ser MEI sem fechar; aqui só conta se o CNPJ saiu do cadastro de ativas.')
    f.append('O cadastro não separa o MEI nos encerramentos pedidos: eles aparecem só no total.')
    return f
