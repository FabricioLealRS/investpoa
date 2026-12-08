"""Agregação das empresas por bairro, a partir das tabelas de trabalho. Portada de gerar_dados.py e gerar_territorial.py (extração original).

Saem só contagens por bairro, atividade e ano. Nada de empresa individual."""
import statistics
from collections import Counter, defaultdict
from datetime import date

from .. import models as m

ATIVA = '02'
ANO_INICIAL = 2019
# Divisões da CNAE 2.0 (dois primeiros dígitos) → seção.
DIVISOES = [('A', 1, 3), ('B', 5, 9), ('C', 10, 33), ('D', 35, 35), ('E', 36, 39), ('F', 41, 43), ('G', 45, 47), ('H', 49, 53), ('I', 55, 56),
            ('J', 58, 63), ('K', 64, 66), ('L', 68, 68), ('M', 69, 75), ('N', 77, 82), ('O', 84, 84), ('P', 85, 85), ('Q', 86, 88),
            ('R', 90, 93), ('S', 94, 96), ('T', 97, 97), ('U', 99, 99)]
DIVISAO_SECAO = {d: letra for letra, ini, fim in DIVISOES for d in range(ini, fim + 1)}
PORTE = {'01': 2, '03': 3, '05': 4}  # microempresa, pequeno porte, demais; 1 = MEI; 0 = não informado


def secao(cnae):
    try:
        return DIVISAO_SECAO.get(int(str(cnae)[:2]), '?')
    except ValueError:
        return '?'


def _mes(d):
    return (d.year - 1970) * 12 + d.month - 1


def _carregar_apoio():
    empresas = {e.chave: (e.porte, float(e.capital_social) if e.capital_social is not None else None) for e in m.EmpresaTrabalho.objects.all()}
    simples = {s.chave: s for s in m.SimplesTrabalho.objects.all()}
    return empresas, simples


def agregar_mapa(competencia):
    """Empresas ativas por bairro (porte, seção, atividade, aberturas em 12 meses, idade). Devolve (por_bairro, resumo_da_cidade, por_bairro_cnae)."""
    empresas, simples = _carregar_apoio()
    ano, mes = map(int, competencia.split('-'))
    ref_mes = (ano - 1970) * 12 + mes - 1
    corte_12m = ref_mes - 11
    novo = lambda: {'ativas': 0, 'soma_idade': 0.0, 'com_inicio': 0, 'aberturas_12m': 0, 'portes': Counter(), 'secoes': Counter(), 'atividades': Counter()}
    por_bairro = defaultdict(novo)
    por_bairro_cnae = defaultdict(Counter)
    total = sem_bairro = 0
    cidade_idade = cidade_com_inicio = 0
    for chave, bairro, cnae, inicio in (m.EstabelecimentoTrabalho.objects.filter(situacao=ATIVA)
                                        .values_list('chave', 'bairro_codigo', 'cnae', 'data_inicio').iterator(chunk_size=20000)):
        s = simples.get(chave)
        mei = bool(s and s.opcao_mei == 'S' and s.data_exclusao_mei is None)
        porte = empresas.get(chave, ('', None))[0]
        p = 1 if mei else PORTE.get(porte, 0)
        total += 1
        if not bairro:
            sem_bairro += 1
            continue
        b = por_bairro[bairro]
        b['ativas'] += 1
        b['portes'][p] += 1
        b['secoes'][secao(cnae)] += 1
        b['atividades'][cnae] += 1
        por_bairro_cnae[bairro][cnae] += 1
        if inicio:
            mi = _mes(inicio)
            if mi >= corte_12m:
                b['aberturas_12m'] += 1
            b['soma_idade'] += (ref_mes - mi) / 12
            b['com_inicio'] += 1
    soma = sum(b['soma_idade'] for b in por_bairro.values())
    com = sum(b['com_inicio'] for b in por_bairro.values())
    resumo = {'competencia_cnpj': competencia, 'total_ativas': total, 'ativas_sem_bairro': sem_bairro,
              'idade_media_empresas_cidade': round(soma / max(1, com), 1), 'mes_referencia': ref_mes}
    return por_bairro, resumo, por_bairro_cnae


def agregar_panorama(competencia):
    """Série anual por bairro (estoque no fim do ano, aberturas, saídas, MEI e Simples), faixas de idade, porte, seção e capital social."""
    empresas, simples = _carregar_apoio()
    ano_ref, mes_ref = (int(x) for x in competencia.split('-'))
    primeiro_do_seguinte = date(ano_ref + (mes_ref == 12), mes_ref % 12 + 1, 1)
    hoje = date.fromordinal(primeiro_do_seguinte.toordinal() - 1)  # último dia da competência
    anos = list(range(ANO_INICIAL, ano_ref + 1))
    cortes = [date(a, 12, 31) if a < ano_ref else hoje for a in anos]
    n = len(anos)
    faixa = lambda x: 0 if x < 2 else 1 if x < 5 else 2 if x < 10 else 3
    B = {b.codigo: {'est': [0] * n, 'ab': [0] * n, 'sai': [0] * n, 'mei': [0] * n, 'mei_ab': [0] * n, 'mei_sai': [0] * n, 'sn': [0] * n,
                    'idade': [0] * 4, 'portes': [0] * 5, 'secoes': Counter(), 'soma_idade': 0.0, 'capital': []} for b in m.Bairro.objects.all()}
    todos_capitais = []
    consulta = (m.EstabelecimentoTrabalho.objects.exclude(bairro_codigo='')
                .values_list('chave', 'bairro_codigo', 'cnae', 'data_inicio', 'situacao', 'data_situacao'))
    for chave, cod, cnae, ini, sit, dsit in consulta.iterator(chunk_size=20000):
        b = B.get(cod)
        if b is None or ini is None:
            continue
        porte, capital = empresas.get(chave, ('', None))
        s = simples.get(chave)
        dsit_ok = dsit if dsit and sit != ATIVA else None
        meis = bool(s and s.opcao_mei == 'S' and s.data_opcao_mei is not None)
        simps = bool(s and s.opcao_simples == 'S' and s.data_opcao_simples is not None)
        dmei, xmei = (s.data_opcao_mei, s.data_exclusao_mei) if s else (None, None)
        dsimp, xsimp = (s.data_opcao_simples, s.data_exclusao_simples) if s else (None, None)
        for i, t in enumerate(cortes):
            if ini <= t and (sit == ATIVA or (dsit_ok and dsit_ok > t)):
                b['est'][i] += 1
                if meis and dmei <= t and (xmei is None or xmei > t):
                    b['mei'][i] += 1
                elif simps and dsimp <= t and (xsimp is None or xsimp > t):
                    b['sn'][i] += 1
        if ANO_INICIAL <= ini.year <= ano_ref:
            b['ab'][ini.year - ANO_INICIAL] += 1
            if meis and dmei.year == ini.year:
                b['mei_ab'][ini.year - ANO_INICIAL] += 1
        if dsit_ok and ANO_INICIAL <= dsit_ok.year <= ano_ref:
            b['sai'][dsit_ok.year - ANO_INICIAL] += 1
        if meis and xmei and ANO_INICIAL <= xmei.year <= ano_ref:
            b['mei_sai'][xmei.year - ANO_INICIAL] += 1
        if sit == ATIVA:
            anos_vida = max(0.0, (hoje - ini).days / 365.25)
            b['idade'][faixa(anos_vida)] += 1
            b['soma_idade'] += anos_vida
            b['portes'][1 if meis and (xmei is None or xmei > hoje) else PORTE.get(porte, 0)] += 1
            b['secoes'][secao(cnae)] += 1
            if capital is not None:
                b['capital'].append(capital)
                todos_capitais.append(capital)
    teto = statistics.quantiles(todos_capitais, n=100)[98] if len(todos_capitais) > 100 else 0
    for b in B.values():
        cap = b.pop('capital')
        ativas = b['est'][-1]
        b['idade_media'] = round(b.pop('soma_idade') / ativas, 1) if ativas else None
        b['cap_med'] = round(statistics.median(cap)) if cap else None
        b['cap_aj'] = round(sum(min(x, teto) for x in cap) / len(cap)) if cap else None
        b['secoes'] = dict(b['secoes'])
    return B, {'competencia': competencia, 'anos': anos, 'cap_teto': round(teto)}
