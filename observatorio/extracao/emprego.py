"""RAIS e CAGED (MTE) lidos em fluxo dos 7z e agregados na hora, só Porto Alegre (município 431490). Método copiado de outra plataforma (carga da RAIS e do CAGED
e modelo de remuneração por CEP).

Nada de vínculo individual é gravado: os microdados passam pela memória e saem como totais da cidade, por setor e por bairro.
Simplificação em relação ao método original: o rateio dos CEPs ambíguos usa o CNPJ da edição mais recente carregada (o método original usa a de
dezembro do ano da RAIS), só o nível R1 (mesma atividade, mesmos bairros), e as médias por porte usam CNAE × tamanho (sem o nível de natureza jurídica)."""
from collections import Counter, defaultdict
from decimal import Decimal

from django.db import connection

from . import leitura
from .agregacao import DIVISAO_SECAO

MUNICIPIO = '431490'
SEXO = {1: 'Homens', 2: 'Mulheres'}
FAIXA_ETARIA = {1: '10 a 14', 2: '15 a 17', 3: '18 a 24', 4: '25 a 29', 5: '30 a 39', 6: '40 a 49', 7: '50 a 64', 8: '65 ou mais'}
ESCOLARIDADE = {1: 'Analfabeto', 2: 'Fundamental incompleto (até 5º ano)', 3: 'Fundamental incompleto (5º ano completo)',
                4: 'Fundamental incompleto (6º ao 9º ano)', 5: 'Fundamental completo', 6: 'Médio incompleto', 7: 'Médio completo',
                8: 'Superior incompleto', 9: 'Superior completo', 10: 'Mestrado', 11: 'Doutorado'}
TEMPO_EMPREGO = {1: 'Até 3 meses', 2: '3 a 6 meses', 3: '6 a 12 meses', 4: '1 a 2 anos', 5: '2 a 3 anos', 6: '3 a 5 anos',
                 7: '5 a 10 anos', 8: '10 anos ou mais'}
FAIXAS_SM = [(1, 'Até 1 SM'), (2, '1 a 2 SM'), (3, '2 a 3 SM'), (5, '3 a 5 SM'), (10, '5 a 10 SM'), (20, '10 a 20 SM'), (1e9, 'Mais de 20 SM')]

# Posições no RAIS_VINC_PUB_SUL (62 colunas, separador vírgula, latin-1) e RAIS_ESTAB_PUB (23 colunas).
V_ATIVO, V_FAIXA_ETARIA, V_TEMPO, V_ESCOLARIDADE, V_MUN_TRAB, V_MUN = 11, 12, 16, 17, 24, 25
V_CNAE_CLASSE, V_REM_NOM, V_REM_SM, V_CNAE_SUB, V_SEXO, V_TAMANHO = 8, 34, 35, 36, 37, 38
E_CNAE_SUB, E_VINC_ATIVOS, E_MUN, E_NATUREZA, E_TAMANHO, E_CEP = 17, 7, 14, 15, 18, 22
COLUNAS_VINC, COLUNAS_ESTAB = 62, 23

MIN_VINCULOS, MIN_ESTABELECIMENTOS, MIN_COBERTURA, MIN_POR_BAIRRO_CNPJ = 30, 5, Decimal('0.7'), 2
PRIOR = Decimal(30)


def _num(v):
    """Número da RAIS: ponto ou vírgula decimal; vazio ou inválido = None."""
    v = (v or '').strip()
    if not v:
        return None
    try:
        return float(v.replace('.', '').replace(',', '.')) if ',' in v else float(v)
    except ValueError:
        return None


def _inteiro(v):
    n = _num(v)
    return int(n) if n is not None else None


def _secao(classe):
    return DIVISAO_SECAO.get(int(classe[:2]), '?') if classe and classe[:2].isdigit() else '?'


def percentil(v, p):
    return v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]


def gini(v):
    n, s = len(v), sum(v)
    if not n or not s:
        return None
    return round(2 * sum((i + 1) * x for i, x in enumerate(v)) / (n * s) - (n + 1) / n, 3)


def resumo_salarios(v):
    v = sorted(v)
    return {'n': len(v), 'media': round(sum(v) / len(v)), 'p10': round(percentil(v, .10)), 'p50': round(percentil(v, .50)),
            'p90': round(percentil(v, .90))}


def _normalizar(t):
    import unicodedata
    return unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().casefold().strip()


def coluna_natureza(cabecalho):
    """Posição da natureza jurídica no cabeçalho da RAIS (o layout muda entre anos); None se não houver."""
    for i, nome in enumerate(cabecalho):
        if 'natureza' in _normalizar(nome):
            return i
    return None


def publico(natureza, secao_letra):
    """Administração pública: natureza jurídica 1xxx; sem natureza no arquivo, a seção O da CNAE."""
    n = (natureza or '').strip()
    return n[:1] == '1' if n else secao_letra == 'O'


def ler_vinculos(caminho, escrever=lambda t: None):
    """Passa pelo arquivo de vínculos uma vez e devolve só agregados da cidade. Vínculo de outro município é descartado.
    Remuneração também é resumida sem a administração pública (natureza jurídica 1xxx), que distorce média e desigualdade da cidade."""
    import csv
    alvo = MUNICIPIO.encode()
    r = {'ativos': 0, 'sexo': Counter(), 'faixa': Counter(), 'escol': Counter(), 'tempo': Counter(), 'setor_n': Counter(),
         'rem': [], 'rem_secao': defaultdict(list), 'rem_tempo': defaultdict(list), 'rem_sexo': defaultdict(list),
         'faixas_sm': [0] * len(FAIXAS_SM), 'celulas': defaultdict(lambda: [0, 0.0, 0]), 'lidas': 0, 'so_trabalho': 0,
         'publicos': 0, 'rem_priv': [], 'setor_pub': Counter(), 'natureza_no_arquivo': False,
         'grupo_n': Counter(), 'grupo_pub': Counter(), 'rem_grupo': defaultdict(list),
         'massa': 0.0, 'massa_secao': defaultdict(float), 'massa_grupo': defaultdict(float)}
    primeira = True
    v_nat = None
    for linha in leitura.linhas_7z(caminho):
        if primeira:
            primeira = False
            v_nat = coluna_natureza(next(csv.reader([linha.decode('latin-1')], delimiter=',')))
            r['natureza_no_arquivo'] = v_nat is not None
            continue
        r['lidas'] += 1
        if alvo not in linha:
            continue
        c = next(__import__('csv').reader([linha.decode('latin-1')], delimiter=','))
        if len(c) != COLUNAS_VINC:
            raise ValueError(f'RAIS vínculos: linha com {len(c)} campos (esperado {COLUNAS_VINC}); o layout mudou.')
        if c[V_MUN].strip() != MUNICIPIO:
            r['so_trabalho'] += c[V_MUN_TRAB].strip() == MUNICIPIO
            continue
        if _inteiro(c[V_ATIVO]) != 1:
            continue
        r['ativos'] += 1
        sexo, faixa, escol, tempo = (_inteiro(c[V_SEXO]), _inteiro(c[V_FAIXA_ETARIA]), _inteiro(c[V_ESCOLARIDADE]), _inteiro(c[V_TEMPO]))
        r['sexo'][sexo] += 1
        r['faixa'][faixa] += 1
        r['escol'][escol] += 1
        r['tempo'][tempo] += 1
        sec = _secao(c[V_CNAE_CLASSE].strip())
        r['setor_n'][sec] += 1
        pub = publico(c[v_nat] if v_nat is not None else '', sec)
        if pub:
            r['publicos'] += 1
            r['setor_pub'][sec] += 1
        grupo = c[V_CNAE_SUB].strip()[:3]
        r['grupo_n'][grupo] += 1
        r['grupo_pub'][grupo] += pub
        celula = r['celulas'][c[V_CNAE_SUB].strip(), _inteiro(c[V_TAMANHO])]
        celula[2] += 1  # total de vínculos da célula
        nom, sm = _num(c[V_REM_NOM]), _num(c[V_REM_SM])
        if nom and nom > 0:
            celula[0] += 1
            celula[1] += nom
            r['rem'].append(nom)
            if not pub:
                r['rem_priv'].append(nom)
            r['rem_secao'][sec].append(nom)
            r['rem_grupo'][grupo].append(nom)
            # Massa salarial: soma das remunerações médias mensais dos vínculos ativos em 31/12 (um mês típico do ano).
            r['massa'] += nom
            r['massa_secao'][sec] += nom
            r['massa_grupo'][grupo] += nom
            if tempo in TEMPO_EMPREGO:
                r['rem_tempo'][tempo].append(nom)
            if sexo in SEXO:
                r['rem_sexo'][sexo].append(nom)
            if sm is not None:
                for i, (lim, _) in enumerate(FAIXAS_SM):
                    if sm < lim:
                        r['faixas_sm'][i] += 1
                        break
    return r


E_VINC_CLT, E_UF = 6, 20
UF_RS = '43'


def ler_estabelecimentos(caminho, estoque=None):
    """Estabelecimentos de Porto Alegre agrupados por (CEP, atividade, tamanho, público): só somas, sem CNPJ nem nome.
    Devolve (grupos, total de declarações, empregadores = estabelecimentos com pelo menos um vínculo ativo em 31/12).
    Se `estoque` (dict) vier, soma nele os vínculos CLT ativos em 31/12 do Brasil, do RS e de Porto Alegre (denominador da conjuntura comparada:
    o CAGED cobre só o emprego com carteira)."""
    import csv
    alvo = MUNICIPIO.encode()
    if estoque is not None:
        estoque.update(br=0, rs=0, poa=0)
    grupos = defaultdict(lambda: {'vinculos': 0, 'estabelecimentos': 0, 'maior': 0})
    total = empregadores = 0
    primeira = True
    for linha in leitura.linhas_7z(caminho):
        if primeira:
            primeira = False
            continue
        if estoque is not None:
            f = linha.split(b',')
            if len(f) == COLUNAS_ESTAB:
                clt = _inteiro(f[E_VINC_CLT].decode('latin-1')) or 0
                if clt > 0:
                    estoque['br'] += clt
                    if f[E_UF].strip(b'" ') == UF_RS.encode():
                        estoque['rs'] += clt
                        if f[E_MUN].strip(b'" ') == alvo:
                            estoque['poa'] += clt
        if alvo not in linha:
            continue
        c = next(csv.reader([linha.decode('latin-1')], delimiter=','))
        if len(c) != COLUNAS_ESTAB:
            raise ValueError(f'RAIS estabelecimentos: linha com {len(c)} campos (esperado {COLUNAS_ESTAB}); o layout mudou.')
        if c[E_MUN].strip() != MUNICIPIO:
            continue
        total += 1
        ativos = _inteiro(c[E_VINC_ATIVOS]) or 0
        if ativos <= 0:
            continue
        empregadores += 1
        cnae = c[E_CNAE_SUB].strip()
        g = grupos[(c[E_CEP].strip(), cnae, _inteiro(c[E_TAMANHO]), publico(c[E_NATUREZA], _secao(cnae[:5])))]
        g['vinculos'] += ativos
        g['estabelecimentos'] += 1
        g['maior'] = max(g['maior'], ativos)
    return grupos, total, empregadores


def montar_painel(r, estabelecimentos_total, ano, secoes):
    """Estruturas do painel de emprego (perfil, remuneração, setores) a partir dos agregados lidos."""
    rem = sorted(r['rem'])
    resumo = resumo_salarios(rem)
    resumo['gini'] = gini(rem)
    resumo['razao_p90_p10'] = round(resumo['p90'] / resumo['p10'], 1) if resumo['p10'] else None
    resumo['razao_p90_p50'] = round(resumo['p90'] / resumo['p50'], 1) if resumo['p50'] else None
    dist = lambda cont, nomes: [[nomes[k], cont.get(k, 0)] for k in nomes]
    priv = sorted(r['rem_priv'])
    resumo_privado = None
    if len(priv) >= MIN_VINCULOS:
        resumo_privado = resumo_salarios(priv)
        resumo_privado['gini'] = gini(priv)
        resumo_privado['razao_p90_p10'] = round(resumo_privado['p90'] / resumo_privado['p10'], 1) if resumo_privado['p10'] else None
        resumo_privado['vinculos'] = r['ativos'] - r['publicos']
    return {
        'ano': ano, 'ativos': r['ativos'], 'estabelecimentos': estabelecimentos_total, 'resumo': resumo, 'massa': round(r['massa']),
        'resumo_privado': resumo_privado, 'publicos': r['publicos'], 'natureza_no_arquivo': r['natureza_no_arquivo'],
        'perfil': {'sexo': dist(r['sexo'], SEXO), 'faixa_etaria': dist(r['faixa'], FAIXA_ETARIA),
                   'escolaridade': dist(r['escol'], ESCOLARIDADE), 'tempo_emprego': dist(r['tempo'], TEMPO_EMPREGO)},
        'faixas_sm': [[nome, n] for (_, nome), n in zip(FAIXAS_SM, r['faixas_sm'])],
        'rem_sexo': [[SEXO[k], resumo_salarios(v)['media'], resumo_salarios(v)['p50']] for k, v in sorted(r['rem_sexo'].items())],
        'rem_tempo': [[TEMPO_EMPREGO[k], resumo_salarios(r['rem_tempo'][k])['media']] for k in TEMPO_EMPREGO if r['rem_tempo'].get(k)],
        'setores': {s: {'vinculos': r['setor_n'].get(s) or None, 'massa': round(r['massa_secao'][s]) if r['massa_secao'].get(s) else None,
                        **({'rem_n': len(r['rem_secao'][s]), 'rem_media': resumo_salarios(r['rem_secao'][s])['media'],
                            'rem_mediana': resumo_salarios(r['rem_secao'][s])['p50']} if len(r['rem_secao'].get(s, [])) >= MIN_VINCULOS else {})}
                    for s in secoes},
        'grupos': {g: {'vinculos': n, 'publicos': r['grupo_pub'].get(g, 0), 'massa': round(r['massa_grupo'][g]) if r['massa_grupo'].get(g) else None,
                       **({'rem_n': len(r['rem_grupo'][g]), 'rem_media': resumo_salarios(r['rem_grupo'][g])['media'],
                           'rem_mediana': resumo_salarios(r['rem_grupo'][g])['p50']} if len(r['rem_grupo'].get(g, [])) >= MIN_VINCULOS else {})}
                   for g, n in r['grupo_n'].items() if g.isdigit()},
    }


def empregadores_por_grupo(grupos):
    """Estabelecimentos com vínculo ativo e vínculos por grupo da CNAE (3 dígitos), a partir dos agregados por CEP: tamanho médio de quem emprega."""
    saida = defaultdict(lambda: [0, 0])
    for (_, cnae, _, _), g in grupos.items():
        if cnae[:3].isdigit():
            saida[cnae[:3]][0] += g['estabelecimentos']
            saida[cnae[:3]][1] += g['vinculos']
    return dict(saida)


# ------------------------------------------------------------------ remuneração e vínculos estimados por bairro

def medias_por_porte(celulas):
    """Média salarial por (CNAE, tamanho): a do CNAE, e a da célula puxada para ela com 30 vínculos de referência (rais_perfis.ajustar)."""
    cnaes = defaultdict(lambda: [0, 0.0, 0])
    for (cnae, _), (n, soma, total) in celulas.items():
        a = cnaes[cnae]
        a[0] += n
        a[1] += soma
        a[2] += total
    medias = {}
    for (cnae, tam), (n, soma, total) in celulas.items():
        pn, ps, pt = cnaes[cnae]
        if pn < 30 or pn < MIN_COBERTURA * pt:
            continue
        media = Decimal(str(ps / pn))
        if n and n >= MIN_COBERTURA * total:
            media = (Decimal(str(soma)) + PRIOR * media) / (n + PRIOR)
        medias[cnae, tam] = media
    return medias


def _ponderar(pesos, medias):
    total = sum(pesos.values())
    cobertos = sum(p for k, p in pesos.items() if k in medias)
    if not total or not cobertos or cobertos < total * MIN_COBERTURA:
        return None
    return (sum(p * medias[k] for k, p in pesos.items() if k in medias) / cobertos).quantize(Decimal('0.01'))


def ceps_por_bairro():
    """Bairros possíveis de cada CEP: pontos do CNEFE com precisão 1 (ponto do endereço) dentro da malha, com o CNPJ da edição mais recente
    como complemento (CEP sem CNEFE) e para contestar o CEP de bairro único. CEP de sufixo 970 a 999 (caixa postal, grande usuário) não localiza."""
    opcoes = defaultdict(set)
    with connection.cursor() as c:
        c.execute("""SELECT e.cep, b.codigo FROM observatorio_enderecocnefe e
                     JOIN observatorio_bairro b ON ST_Covers(b.geom, ST_SetSRID(ST_MakePoint(e.longitude, e.latitude), 4326))
                     WHERE e.nv_geo_coord = 1 AND e.cep <> '' GROUP BY 1, 2""")
        for cep, bairro in c.fetchall():
            opcoes[cep].add(bairro)
        c.execute("""SELECT cep, bairro_codigo, count(*) FROM observatorio_estabelecimentotrabalho
                     WHERE situacao = '02' AND bairro_codigo <> '' AND cep <> '' GROUP BY 1, 2""")
        cnpj = defaultdict(Counter)
        for cep, bairro, n in c.fetchall():
            cnpj[cep][bairro] = n
    for cep, cont in cnpj.items():
        if cep not in opcoes:
            opcoes[cep] = set(cont)
        elif len(opcoes[cep]) == 1 and cont and cont[next(iter(opcoes[cep]))] < max(cont.values()):
            opcoes[cep] |= set(cont)  # o CNPJ contesta o bairro único do CNEFE
    for cep in list(opcoes):
        if len(cep) == 8 and cep.isdigit() and int(cep[5:]) >= 970:
            opcoes[cep] = {None}
    return opcoes, cnpj


def pesos_cnpj_por_atividade():
    """Estabelecimentos ativos por (CEP, CNAE) e bairro, para o rateio R1."""
    pesos = defaultdict(lambda: defaultdict(Counter))
    with connection.cursor() as c:
        c.execute("""SELECT cep, cnae, bairro_codigo, count(*) FROM observatorio_estabelecimentotrabalho
                     WHERE situacao = '02' AND bairro_codigo <> '' AND cep <> '' AND geo_precisao = 'ponto_exato' GROUP BY 1, 2, 3""")
        for cep, cnae, bairro, n in c.fetchall():
            pesos[cep][cnae][bairro] = n
    return pesos


def estimar_bairros(grupos, celulas, bairros):
    """({codigo: {'vinculos', 'estabelecimentos', 'media', 'privados', 'secoes'}}, % dos vínculos da cidade localizados em bairro).
    Só bairros elegíveis (≥5 estabelecimentos, ≥30 vínculos, nenhum com mais da metade). A remuneração do bairro é a esperada pela composição
    de atividades e portes (médias da cidade por CNAE × tamanho), não o salário observado no bairro."""
    opcoes, _ = ceps_por_bairro()
    medias = medias_por_porte(celulas)
    por_bairro = {b: {'porte': Counter(), 'estab': 0, 'maior': 0, 'privados': 0, 'secoes': Counter(), 'porte_secao': defaultdict(Counter)} for b in bairros}
    total = localizados_cidade = 0
    for (cep, cnae, tam, pub), g in grupos.items():
        total += g['vinculos']
        cand = opcoes.get(cep, set())
        if None in cand or not cand:
            continue
        if len(cand) == 1:
            b = por_bairro.get(next(iter(cand)))
            if b is not None:
                localizados_cidade += g['vinculos']
                b['porte'][cnae, tam] += g['vinculos']
                b['estab'] += g['estabelecimentos']
                b['maior'] = max(b['maior'], g['maior'])
                b['secoes'][_secao(cnae[:5])] += g['vinculos']
                b['porte_secao'][_secao(cnae[:5])][cnae, tam] += g['vinculos']
                if not pub:
                    b['privados'] += g['vinculos']
    saida = {}
    for cod, b in por_bairro.items():
        localizados = sum(b['porte'].values())
        if localizados < MIN_VINCULOS or b['estab'] < MIN_ESTABELECIMENTOS or 2 * b['maior'] > localizados:
            continue
        media = _ponderar(b['porte'], medias)
        # Massa salarial estimada por seção: vínculos da seção × remuneração esperada da seção (mesmo modelo da remuneração do bairro).
        massa = {}
        for s, pesos in b['porte_secao'].items():
            ms = _ponderar(pesos, medias)
            if ms is not None:
                massa[s] = round(float(ms) * sum(pesos.values()))
        saida[cod] = {'vinculos': localizados, 'estabelecimentos': b['estab'], 'media': round(media) if media is not None else None,
                      'privados': b['privados'], 'secoes': dict(b['secoes']), 'massa_secoes': massa}
    cobertura = round(100 * localizados_cidade / total, 1) if total else None
    return saida, cobertura


# ------------------------------------------------------------------ CAGED

C_COMPETENCIA, C_UF, C_MUN, C_SECAO, C_SUBCLASSE, C_SALDO, C_CBO, C_INTERMITENTE, C_SALARIO = 0, 2, 3, 4, 5, 6, 7, 18, 20
COLUNAS_CAGED = {'MOV': 28, 'FOR': 28, 'EXC': 30}
SALARIO_MIN, SALARIO_MAX = 300, 200000  # fora disso é erro de declaração ou salário por hora/tarefa


def ler_caged(caminho, tipo, salarios=None, extra=None):
    """Admissões e desligamentos de Porto Alegre por (mês de movimentação, seção, grupo da CNAE): MOV e FOR somam, EXC retira a
    movimentação original. Se `salarios` (dict) vier, guarda nele o salário de cada admissão (sem trabalho intermitente) por (mês, seção, grupo).
    Se `extra` (dict) vier, soma nele: 'uf' → {(mês, 'br'|'rs', ±1): movimentações} para comparar Porto Alegre com o RS e o Brasil, e
    'cbo' → {(mês, ocupação CBO 2002, ±1): movimentações} de Porto Alegre, com os salários de admissão em 'cbo_sal' → {(mês, CBO): [salários]}."""
    import csv
    alvo = MUNICIPIO.encode()
    rs = UF_RS.encode()
    peso = -1 if tipo == 'EXC' else 1
    saida = defaultdict(int)
    if extra is not None:
        for k in ('uf', 'cbo'):
            extra.setdefault(k, defaultdict(int))
        extra.setdefault('cbo_sal', {})
    primeira = True
    for linha in leitura.linhas_7z(caminho):
        if primeira:
            primeira = False
            continue
        if extra is not None:
            f = linha.split(b';', 7)
            if len(f) >= 7 and f[C_SALDO] in (b'1', b'-1'):
                mes, s = f[C_COMPETENCIA].decode(), int(f[C_SALDO])
                extra['uf'][mes, 'br', s] += peso
                if f[C_UF] == rs:
                    extra['uf'][mes, 'rs', s] += peso
        if alvo not in linha:
            continue
        c = next(csv.reader([linha.decode('utf-8-sig')], delimiter=';'))
        if len(c) != COLUNAS_CAGED[tipo]:
            raise ValueError(f'CAGED{tipo}: linha com {len(c)} campos (esperado {COLUNAS_CAGED[tipo]}); o layout mudou.')
        if c[C_MUN].strip() != MUNICIPIO:
            continue
        saldo = _inteiro(c[C_SALDO])
        if saldo in (1, -1):
            chave = (c[C_COMPETENCIA].strip(), c[C_SECAO].strip() or '?', c[C_SUBCLASSE].strip()[:3])
            saida[(*chave, saldo)] += peso
            cbo = c[C_CBO].strip()
            if extra is not None and cbo.isdigit():
                extra['cbo'][chave[0], cbo, saldo] += peso
            if salarios is not None and saldo == 1 and tipo != 'EXC' and c[C_INTERMITENTE].strip() != '1':
                sal = _num(c[C_SALARIO])
                if sal is not None and SALARIO_MIN <= sal <= SALARIO_MAX:
                    salarios.setdefault(chave, []).append(sal)
                    if extra is not None and cbo.isdigit():
                        extra['cbo_sal'].setdefault((chave[0], cbo), []).append(sal)
    return saida
