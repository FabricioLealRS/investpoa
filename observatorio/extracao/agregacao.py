"""Agregação das empresas por bairro, a partir das tabelas de trabalho. Portada de gerar_dados.py e gerar_territorial.py (extração original).

Saem só contagens por bairro, atividade, seção e ano. Nada de empresa individual.

Leitura econômica do cadastro (ver extracao/classificacao.py e a página de Metodologia):
- "Empresa" é só natureza jurídica empresarial, sem holdings; condomínios, entidades e órgãos públicos são contados à parte.
- MEI e Simples em cada data vêm das datas de opção e exclusão, não da situação atual (quem já foi MEI e saiu continua contando no passado).
- Saídas do cadastro são separadas pelo motivo: encerramento declarado, reorganização e saída administrativa.
"""
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from .. import models as m
from . import classificacao as cl

ATIVA = cl.ATIVA
ANO_INICIAL = 2019
# Divisões da CNAE 2.0 (dois primeiros dígitos) → seção.
DIVISOES = [('A', 1, 3), ('B', 5, 9), ('C', 10, 33), ('D', 35, 35), ('E', 36, 39), ('F', 41, 43), ('G', 45, 47), ('H', 49, 53), ('I', 55, 56),
            ('J', 58, 63), ('K', 64, 66), ('L', 68, 68), ('M', 69, 75), ('N', 77, 82), ('O', 84, 84), ('P', 85, 85), ('Q', 86, 88),
            ('R', 90, 93), ('S', 94, 96), ('T', 97, 97), ('U', 99, 99)]
DIVISAO_SECAO = {d: letra for letra, ini, fim in DIVISOES for d in range(ini, fim + 1)}
PORTE = {'01': 2, '03': 3, '05': 4}  # microempresa, pequeno porte, demais; 1 = MEI; 0 = não informado
SOBREVIVENCIA_ANOS = (1, 2, 3, 5)
MIN_CAPITAL = 30  # empresas com capital informado para mostrar a mediana do setor
DESENQUADRAMENTO_FOLGA = timedelta(days=90)  # saiu do MEI e continuou ativa pelo menos 90 dias: mudou de regime, não fechou


def secao(cnae):
    try:
        return DIVISAO_SECAO.get(int(str(cnae)[:2]), '?')
    except ValueError:
        return '?'


def _mes(d):
    return (d.year - 1970) * 12 + d.month - 1


def _fim_competencia(competencia):
    ano, mes = (int(x) for x in competencia.split('-'))
    seguinte = date(ano + (mes == 12), mes % 12 + 1, 1)
    return seguinte - timedelta(days=1)


def _aniversario(d, anos):
    try:
        return d.replace(year=d.year + anos)
    except ValueError:  # 29 de fevereiro
        return d.replace(year=d.year + anos, day=28)


def _carregar_apoio():
    empresas = {e.chave: (e.porte, float(e.capital_social) if e.capital_social is not None else None, e.natureza)
                for e in m.EmpresaTrabalho.objects.all()}
    simples = {s.chave: s for s in m.SimplesTrabalho.objects.all()}
    return empresas, simples


def _motivos():
    try:
        return m.ResumoCidade.objects.get(chave='cnpj_tabelas').dados.get('motivos', {})
    except m.ResumoCidade.DoesNotExist:
        return {}


def mei_em(s, t):
    """MEI na data t, pelas datas (independe de a empresa ser MEI hoje)."""
    return bool(s and s.data_opcao_mei and s.data_opcao_mei <= t and (s.data_exclusao_mei is None or s.data_exclusao_mei > t))


def simples_em(s, t):
    return bool(s and s.data_opcao_simples and s.data_opcao_simples <= t and (s.data_exclusao_simples is None or s.data_exclusao_simples > t))


def agregar_mapa(competencia):
    """Empresas ativas por bairro, resumo municipal, contagens por CNAE e perfil por setor, regime e porte."""
    empresas, simples = _carregar_apoio()
    hoje = _fim_competencia(competencia)
    ref_mes = _mes(hoje)
    corte_12m = ref_mes - 11
    novo = lambda: {'ativas': 0, 'soma_idade': 0.0, 'com_inicio': 0, 'aberturas_12m': 0, 'portes': Counter(), 'secoes': Counter(),
                    'atividades': Counter(), 'mei_negocio': 0, 'mei_servico': 0, 'outros': 0, 'filiais': 0}
    por_bairro = defaultdict(novo)
    por_bairro_cnae = defaultdict(Counter)
    perfil_setorial = Counter()
    total = sem_bairro = cadastros = 0
    outros_cidade = Counter()
    for chave, bairro, cnae, inicio, matriz in (m.EstabelecimentoTrabalho.objects.filter(situacao=ATIVA)
                                                .values_list('chave', 'bairro_codigo', 'cnae', 'data_inicio', 'matriz').iterator(chunk_size=20000)):
        porte, _, natureza = empresas.get(chave, ('', None, ''))
        cadastros += 1
        cat = cl.categoria(natureza, cnae)
        if cat != 'empresa':
            outros_cidade[cat] += 1
            if bairro:
                por_bairro[bairro]['outros'] += 1
            continue
        opcao = simples.get(chave)
        mei = mei_em(opcao, hoje)
        p = 1 if mei else PORTE.get(porte, 0)
        regime = 'mei' if mei else ('simples' if simples_em(opcao, hoje) else 'fora_simples')
        perfil_setorial[bairro, cnae[:3], regime, PORTE.get(porte, 0)] += 1
        total += 1
        if not bairro:
            sem_bairro += 1
            continue
        b = por_bairro[bairro]
        b['ativas'] += 1
        b['portes'][p] += 1
        b['secoes'][secao(cnae)] += 1
        b['atividades'][cnae] += 1
        if mei:
            b[cl.tipo_negocio(cnae, True)] += 1
        if not matriz:
            b['filiais'] += 1
        por_bairro_cnae[bairro][cnae] += 1
        if inicio:
            mi = _mes(inicio)
            if mi >= corte_12m:
                b['aberturas_12m'] += 1
            b['soma_idade'] += (ref_mes - mi) / 12
            b['com_inicio'] += 1
    soma = sum(b['soma_idade'] for b in por_bairro.values())
    com = sum(b['com_inicio'] for b in por_bairro.values())
    resumo = {'competencia_cnpj': competencia, 'total_ativas': total, 'ativas_sem_bairro': sem_bairro, 'total_cadastros': cadastros,
              'outros_cadastros': dict(outros_cidade), 'idade_media_empresas_cidade': round(soma / max(1, com), 1), 'mes_referencia': ref_mes}
    return por_bairro, resumo, por_bairro_cnae, perfil_setorial


def agregar_panorama(competencia):
    """Série anual por bairro (estoque no fim do ano, aberturas, saídas por motivo, MEI e Simples), faixas de idade, porte, seção,
    capital social, série mensal da cidade e sobrevivência por coorte (cidade × seção)."""
    empresas, simples = _carregar_apoio()
    motivos = _motivos()
    hoje = _fim_competencia(competencia)
    ano_ref = hoje.year
    anos = list(range(ANO_INICIAL, ano_ref + 1))
    cortes = [date(a, 12, 31) if a < ano_ref else hoje for a in anos]
    n = len(anos)
    faixa = lambda x: 0 if x < 2 else 1 if x < 5 else 2 if x < 10 else 3
    chaves_serie = ('est', 'ab', 'sai', 'mei', 'mei_ab', 'mei_sai', 'sn', 'mei_srv', 'mei_desenq', 'sai_enc', 'sai_adm', 'sai_reorg', 'outros')
    B = {b.codigo: {**{k: [0] * n for k in chaves_serie}, 'idade': [0] * 4, 'portes': [0] * 5, 'secoes': Counter(), 'soma_idade': 0.0, 'capital': []}
         for b in m.Bairro.objects.all()}
    meses = [f'{a}-{mm:02d}' for a in anos for mm in range(1, 13) if date(a, mm, 1) <= hoje]
    idx_mes = {x: i for i, x in enumerate(meses)}
    mensal = {k: [0] * len(meses) for k in ('ab', 'mei_ab', 'sai_enc', 'sai_adm', 'sai_reorg', 'mei_desenq')}
    # Mês a mês por recorte (um de cada vez: bairro, setor ou porte): aberturas, encerramentos declarados e saídas administrativas.
    novo_mensal = lambda: {k: [0] * len(meses) for k in ('ab', 'sai_enc', 'sai_adm')}
    mensal_bairro, mensal_secao, mensal_porte = defaultdict(novo_mensal), defaultdict(novo_mensal), defaultdict(novo_mensal)

    def contar_mes(chave, mes, cod, letra, porte_i):
        i = idx_mes[mes]
        mensal_secao[letra][chave][i] += 1
        mensal_porte[porte_i][chave][i] += 1
        if cod:
            mensal_bairro[cod][chave][i] += 1
    # Sobrevivência: (ano da coorte, seção, nasceu MEI) → por horizonte [elegíveis, ainda ativas]
    sobrev = defaultdict(lambda: {k: [0, 0] for k in SOBREVIVENCIA_ANOS})
    # Setores (grupo da CNAE, 3 dígitos), cidade inteira: série anual e sobrevivência de todas as coortes somadas, por nasceu MEI.
    G = defaultdict(lambda: {'est': [0] * n, 'ab': [0] * n, 'enc': [0] * n, 'adm': [0] * n, 'mei': 0, 'mei_srv': 0, 'filiais': 0,
                             'soma_idade': 0.0, 'sv': {0: {k: [0, 0] for k in SOBREVIVENCIA_ANOS}, 1: {k: [0, 0] for k in SOBREVIVENCIA_ANOS}},
                             'portes': [0] * 5, 'cap': [], 'cap_nm': []})
    todos_capitais = []
    # Estabelecimentos sem bairro identificado entram nos totais da cidade (série mensal, sobrevivência, setores), mas não nos bairros.
    sem_bairro = {**{k: [0] * n for k in chaves_serie}, 'idade': [0] * 4, 'portes': [0] * 5, 'secoes': Counter(), 'soma_idade': 0.0, 'capital': []}
    consulta = m.EstabelecimentoTrabalho.objects.values_list('chave', 'bairro_codigo', 'cnae', 'data_inicio', 'situacao', 'data_situacao',
                                                            'motivo_situacao', 'matriz')
    for chave, cod, cnae, ini, sit, dsit, motivo, matriz in consulta.iterator(chunk_size=20000):
        if ini is None:
            continue
        b = B.get(cod) if cod else None
        localizado = b is not None
        if b is None:
            b = sem_bairro
        porte, capital, natureza = empresas.get(chave, ('', None, ''))
        dsit_ok = dsit if dsit and sit != ATIVA else None
        ativa_em = lambda t: ini <= t and (sit == ATIVA or (dsit_ok is not None and dsit_ok > t))
        if cl.categoria(natureza, cnae) != 'empresa':
            for i, t in enumerate(cortes):
                if ativa_em(t):
                    b['outros'][i] += 1
            continue
        s = simples.get(chave)
        servico = cnae in cl.MEI_SERVICO_EMPRESAS
        letra_mes = secao(cnae)
        porte_mes = 1 if mei_em(s, hoje) else PORTE.get(porte, 0)
        cod_mes = cod if localizado else None
        g = G[(cnae or '???')[:3]]
        for i, t in enumerate(cortes):
            if ativa_em(t):
                b['est'][i] += 1
                g['est'][i] += 1
                if mei_em(s, t):
                    b['mei'][i] += 1
                    if servico:
                        b['mei_srv'][i] += 1
                elif simples_em(s, t):
                    b['sn'][i] += 1
        dmei = s.data_opcao_mei if s else None
        xmei = s.data_exclusao_mei if s else None
        nasceu_mei = bool(dmei and abs((dmei - ini).days) <= 60)
        if ANO_INICIAL <= ini.year <= ano_ref and ini <= hoje:
            b['ab'][ini.year - ANO_INICIAL] += 1
            g['ab'][ini.year - ANO_INICIAL] += 1
            mensal['ab'][idx_mes[f'{ini.year}-{ini.month:02d}']] += 1
            contar_mes('ab', f'{ini.year}-{ini.month:02d}', cod_mes, letra_mes, porte_mes)
            if dmei and dmei.year == ini.year:
                b['mei_ab'][ini.year - ANO_INICIAL] += 1
                mensal['mei_ab'][idx_mes[f'{ini.year}-{ini.month:02d}']] += 1
        if dsit_ok and ANO_INICIAL <= dsit_ok.year <= ano_ref and dsit_ok <= hoje:
            tipo = cl.tipo_saida(sit, motivo, motivos)
            i = dsit_ok.year - ANO_INICIAL
            b['sai'][i] += 1
            chave_tipo = {'encerramento': 'sai_enc', 'administrativa': 'sai_adm', 'reorganizacao': 'sai_reorg'}[tipo]
            b[chave_tipo][i] += 1
            if tipo == 'encerramento':
                g['enc'][i] += 1
            elif tipo == 'administrativa':
                g['adm'][i] += 1
            mensal[chave_tipo][idx_mes[f'{dsit_ok.year}-{dsit_ok.month:02d}']] += 1
            if chave_tipo in ('sai_enc', 'sai_adm'):
                contar_mes(chave_tipo, f'{dsit_ok.year}-{dsit_ok.month:02d}', cod_mes, letra_mes, porte_mes)
        if xmei and ANO_INICIAL <= xmei.year <= ano_ref and xmei <= hoje and dmei and dmei <= xmei:
            i = xmei.year - ANO_INICIAL
            b['mei_sai'][i] += 1
            if sit == ATIVA or (dsit_ok and dsit_ok > xmei + DESENQUADRAMENTO_FOLGA):
                b['mei_desenq'][i] += 1
                mensal['mei_desenq'][idx_mes[f'{xmei.year}-{xmei.month:02d}']] += 1
        if ANO_INICIAL <= ini.year <= ano_ref:
            coorte = sobrev[ini.year, secao(cnae), nasceu_mei]
            sv = g['sv'][int(nasceu_mei)]
            for k in SOBREVIVENCIA_ANOS:
                t = _aniversario(ini, k)
                if t <= hoje:
                    viva = ativa_em(t)
                    coorte[k][0] += 1
                    coorte[k][1] += viva
                    sv[k][0] += 1
                    sv[k][1] += viva
        if sit == ATIVA:
            g['soma_idade'] += max(0.0, (hoje - ini).days / 365.25)
            if not matriz:
                g['filiais'] += 1
            mei_hoje = mei_em(s, hoje)
            if mei_hoje:
                g['mei'] += 1
                g['mei_srv'] += servico
            # Porte e capital social do setor (cidade): porte como no bairro (MEI pelas datas de opção; os demais pelo porte declarado).
            g['portes'][1 if mei_hoje else PORTE.get(porte, 0)] += 1
            if capital is not None:
                g['cap'].append(capital)
                if not mei_hoje:
                    g['cap_nm'].append(capital)
            anos_vida = max(0.0, (hoje - ini).days / 365.25)
            b['idade'][faixa(anos_vida)] += 1
            b['soma_idade'] += anos_vida
            b['portes'][1 if mei_em(s, hoje) else PORTE.get(porte, 0)] += 1
            b['secoes'][secao(cnae)] += 1
            if capital is not None:
                b['capital'].append(capital)
                if localizado:
                    todos_capitais.append(capital)
    teto = statistics.quantiles(todos_capitais, n=100)[98] if len(todos_capitais) > 100 else 0
    for b in B.values():
        cap = b.pop('capital')
        ativas = b['est'][-1]
        b['idade_media'] = round(b.pop('soma_idade') / ativas, 1) if ativas else None
        b['cap_med'] = round(statistics.median(cap)) if cap else None
        b['cap_aj'] = round(sum(min(x, teto) for x in cap) / len(cap)) if cap else None
        b['secoes'] = dict(b['secoes'])
    sobrevivencia = [[c, sec, int(nm), *[v for k in SOBREVIVENCIA_ANOS for v in g[k]]] for (c, sec, nm), g in sorted(sobrev.items())]
    grupos = {}
    for cod_g, g in sorted(G.items()):
        ativas = g['est'][-1]
        grupos[cod_g] = {'est': g['est'], 'ab': g['ab'], 'enc': g['enc'], 'adm': g['adm'], 'mei': g['mei'], 'mei_srv': g['mei_srv'],
                         'filiais': g['filiais'], 'idade_media': round(g['soma_idade'] / ativas, 1) if ativas else None,
                         'sv': {str(nm): [v for k in SOBREVIVENCIA_ANOS for v in g['sv'][nm][k]] for nm in (0, 1)},
                         # [não informado, MEI, micro, pequeno porte, demais] e capital social mediano (todas e sem MEI), só com 30 empresas ou mais.
                         'portes': g['portes'],
                         'cap_med': round(statistics.median(g['cap'])) if len(g['cap']) >= MIN_CAPITAL else None,
                         'cap_med_nm': round(statistics.median(g['cap_nm'])) if len(g['cap_nm']) >= MIN_CAPITAL else None}
    meta = {'competencia': competencia, 'anos': anos, 'cap_teto': round(teto),
            'sem_bairro': {'est': sem_bairro['est'], 'ab': sem_bairro['ab'], 'sai_enc': sem_bairro['sai_enc'], 'sai_adm': sem_bairro['sai_adm']},
            'mensal': {'meses': meses, **mensal, 'bairros': dict(mensal_bairro), 'secoes': dict(mensal_secao),
                       'portes': {str(k): v for k, v in sorted(mensal_porte.items())}},
            'sobrevivencia': {'horizontes': list(SOBREVIVENCIA_ANOS),
                              'colunas': ['coorte', 'secao', 'nasceu_mei'] + [f'{x}_{k}' for k in SOBREVIVENCIA_ANOS for x in ('n', 'vivas')],
                              'linhas': sobrevivencia}}
    return B, meta, grupos
