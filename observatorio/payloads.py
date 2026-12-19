"""Reconstrói, a partir do banco, as estruturas que o front-end lê (window.DADOS, TERRITORIAL e EMPREGO)."""
from django.core.cache import cache

import unicodedata

from . import models as m


def _bairros():
    """Bairros em ordem alfabética sem depender da collation do banco (acentos não mudam a ordem)."""
    chave = lambda b: unicodedata.normalize('NFKD', b.nome).encode('ascii', 'ignore').decode().casefold()
    return sorted(m.Bairro.objects.all(), key=chave)


def _secoes():
    return list(m.Secao.objects.all())


def dados_mapa():
    r = dict(m.ResumoCidade.objects.get(chave='mapa').dados)
    secoes = _secoes()
    feicoes = []
    for b in _bairros():
        feicoes.append({'type': 'Feature', 'geometry': b.geometria, 'properties': {
            'codigo': b.codigo, 'nome': b.nome, 'area_km2': b.area_km2, 'populacao': b.populacao,
            'domicilios': b.domicilios, 'renda_media': b.renda_media, 'pct_20a59': b.pct_20a59, 'ativas': b.ativas,
            'aberturas_12m': b.aberturas_12m, 'portes': b.portes, 'secoes': b.secoes, 'atividades': b.atividades_top,
            'idade_media_empresas': b.idade_media_empresas,
            'outros_cadastros': b.outros_cadastros, 'filiais': b.filiais,
            # Só para o telão descontar o MEI das contagens (soma dos dois tipos de MEI ativos; nulo se faltar algum).
            'mei': b.mei_negocio + b.mei_servico if b.mei_negocio is not None and b.mei_servico is not None else None}})
    por_bairro = {}
    for cod, cnae, n in m.EmpresasBairroAtividade.objects.values_list('bairro__codigo', 'atividade__codigo', 'ativas').iterator():
        por_bairro.setdefault(cod, {})[cnae] = n
    return {
        'resumo': r,
        'secoes': {s.letra: s.nome for s in secoes},
        'portes': m.ResumoCidade.objects.get(chave='portes').dados,
        'cnaes': dict(m.Atividade.objects.filter(codigo__regex=r'^.{7}$').values_list('codigo', 'descricao')),
        'atividades_bairro': por_bairro,
        'mascara': m.ResumoCidade.objects.get(chave='mascara').dados,
        'bairros': {'type': 'FeatureCollection', 'features': feicoes},
    }


def dados_territorial():
    meta = m.ResumoCidade.objects.get(chave='panorama').dados
    series = {}
    for s in m.SerieEmpresasAno.objects.order_by('bairro_id', 'ano'):
        series.setdefault(s.bairro_id, []).append(s)
    bairros = []
    for b in _bairros():
        ss = series.get(b.id, [])
        bairros.append({
            'c': b.codigo, 'n': b.nome, 'est': [s.ativas for s in ss], 'ab': [s.aberturas for s in ss],
            'sai': [s.saidas for s in ss], 'mei': [s.mei for s in ss], 'mei_ab': [s.mei_aberturas for s in ss], 'sn': [s.simples for s in ss],
            'sai_enc': [s.saidas_encerramento for s in ss], 'sai_adm': [s.saidas_administrativas for s in ss],
            'sai_reorg': [s.saidas_reorganizacao for s in ss], 'outros': [s.outros_cadastros for s in ss], 'idade': b.pan_idade,
            'portes': b.pan_portes, 'secoes': b.pan_secoes, 'idade_media': b.pan_idade_media,
            'cap_med': b.capital_mediano, 'cap_aj': b.capital_ajustado})
    return {**meta, 'bairros': bairros}


def dados_emprego():
    meta = m.ResumoCidade.objects.get(chave='emprego').dados
    dist = {}
    for d in m.DistribuicaoCidade.objects.all():
        dist.setdefault(d.tipo, []).append(d)
    par = lambda tipo: [[d.rotulo, d.valor] for d in dist.get(tipo, [])]
    setores = list(m.SetorEmprego.objects.select_related('secao'))
    bairros = {}
    for e in m.EmpregoBairro.objects.select_related('bairro'):
        v = {'vinculos': e.vinculos, 'estabelecimentos': e.estabelecimentos, 'media': e.remuneracao_media,
             'privados': e.vinculos_privados, 'secoes': e.secoes or None}
        bairros[e.bairro.codigo] = {k: x for k, x in v.items() if x is not None}
    priv = m.ResumoCidade.objects.filter(chave='remuneracao_privada').first()
    caged_setores = m.ResumoCidade.objects.filter(chave='caged_setores').first()
    cs = caged_setores.dados if caged_setores else {}
    resumo = lambda chave: (m.ResumoCidade.objects.filter(chave=chave).first() or m.ResumoCidade(dados=None)).dados
    comparacao = resumo('caged_comparacao')
    return {
        'salario_admissao': {'cidade': cs.get('salario_admissao_cidade'), 'secoes': cs.get('salario_admissao_secao') or {},
                             'inicio': cs.get('inicio'), 'fim': cs.get('fim')},
        **meta,
        'perfil': {k: par(k) for k in ('sexo', 'faixa_etaria', 'escolaridade', 'tempo_emprego')},
        'remuneracao': {
            'resumo': m.ResumoCidade.objects.get(chave='remuneracao').dados,
            'resumo_privado': priv.dados if priv else None,
            'faixas_sm': par('faixas_sm'),
            'por_sexo': [[d.rotulo, d.valor, d.valor2] for d in dist.get('rem_sexo', [])],
            'por_tempo': par('rem_tempo'),
            'por_setor': [[s.secao.letra, s.secao.nome, s.rem_vinculos, s.rem_media, s.rem_mediana]
                          for s in setores if s.rem_vinculos is not None],
        },
        'vinculos_setor': [[s.secao.letra, s.secao.nome, s.vinculos] for s in setores if s.vinculos is not None],
        'caged': {
            'meses': [[x.mes, x.admissoes, x.desligamentos] for x in m.MovimentoCaged.objects.all()],
            'setores_12m': [[s.secao.letra, s.secao.nome, s.caged_admissoes_12m, s.caged_desligamentos_12m]
                            for s in setores if s.caged_admissoes_12m is not None],
            'setores_mensal': cs.get('setores_mensal'),
        },
        'bairros': bairros,
        # Massa salarial mensal (RAIS): por seção na cidade e, por bairro, estimada por seção.
        'massa_salarial': {'secoes': resumo('massa_setores') or {}, 'bairros': resumo('massa_bairros') or {}},
        # Ocupações (CBO 2002) que mais contrataram em 12 meses (CAGED), e o saldo mensal de Porto Alegre, do RS e do Brasil com o estoque CLT da RAIS.
        'ocupacoes': _ocupacoes_com_nomes(resumo('caged_ocupacoes'), resumo('cbo_nomes')),
        'comparacao': {**comparacao, 'estoque': resumo('estoque_clt')} if comparacao else None,
    }


def caged_janelas():
    """Janelas de 12 meses do CAGED por mês de referência (salário de admissão e ocupações, com o nome de cada ocupação) e a mediana de admissão de cada
    mês. Fica fora do dados_emprego para não pesar nos arquivos que o navegador baixa. Vazio se ainda não foi carregado."""
    r = m.ResumoCidade.objects.filter(chave='caged_janelas').first()
    d = r.dados if r else {}
    nomes = ((m.ResumoCidade.objects.filter(chave='cbo_nomes').first() or m.ResumoCidade(dados={})).dados or {}).get('nomes') or {}
    janelas = {mes: {**j, 'nomes': {o[0]: nomes[o[0]] for o in j.get('ocupacoes', []) if o[0] in nomes}} for mes, j in (d.get('janelas') or {}).items()}
    return {'janelas': janelas, 'salario_mensal': d.get('salario_mensal') or {}}


def _ocupacoes_com_nomes(ocupacoes, dicionario):
    """Junta ao bloco de ocupações o nome de cada código listado (dicionário da CBO), se já foi carregado."""
    if not ocupacoes or not dicionario:
        return ocupacoes
    nomes = dicionario.get('nomes') or {}
    return {**ocupacoes, 'nomes': {o[0]: nomes[o[0]] for o in ocupacoes.get('ocupacoes', []) if o[0] in nomes}}


def _nomes_grupos():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).parent / 'extracao' / 'cnae_grupos.json').read_text(encoding='utf-8'))


def dados_setores():
    """Setores (grupo da CNAE, 3 primeiros dígitos) na cidade: empresas, série anual, sobrevivência, empregos formais, remuneração,
    saldo e salário de admissão em 12 meses e os bairros onde cada setor está. Só totais."""
    base = m.ResumoCidade.objects.get(chave='setores').dados
    rais = (m.ResumoCidade.objects.filter(chave='emprego_grupos').first() or m.ResumoCidade(dados={})).dados
    caged = (m.ResumoCidade.objects.filter(chave='caged_setores').first() or m.ResumoCidade(dados={})).dados
    nomes = _nomes_grupos()
    por_bairro = {}
    for cod, cnae, n in m.EmpresasBairroAtividade.objects.values_list('bairro__codigo', 'atividade__codigo', 'ativas').iterator():
        g = por_bairro.setdefault(cnae[:3], {})
        g[cod] = g.get(cod, 0) + n
    grupos = {}
    for g, d in base['grupos'].items():
        if g not in nomes:
            continue
        r, c = rais.get(g) or {}, (caged.get('grupos') or {}).get(g)
        grupos[g] = {'n': nomes[g]['nome'], 's': nomes[g]['secao'], **d,
                     'rais': [r.get('vinculos'), r.get('publicos'), r.get('rem_media'), r.get('rem_mediana'), r.get('empregadores'), r.get('massa')] if r else None,
                     'caged': c, 'bairros': sorted(([cod, n] for cod, n in por_bairro.get(g, {}).items()), key=lambda x: -x[1])}
    emprego = m.ResumoCidade.objects.filter(chave='emprego').first()
    return {
        'competencia': base['competencia'], 'anos': base['anos'], 'horizontes': base['horizontes'],
        'secoes': {x.letra: x.nome for x in _secoes()},
        'bairros': {b.codigo: [b.nome, b.populacao] for b in _bairros()},
        'ano_rais': emprego.dados.get('ano_rais') if emprego else None,
        'massa_cidade': emprego.dados.get('massa') if emprego else None,
        'caged_periodo': [caged.get('inicio'), caged.get('fim')],
        'salario_admissao_cidade': caged.get('salario_admissao_cidade'),
        'salario_admissao_secao': caged.get('salario_admissao_secao') or {},
        'grupos': grupos,
    }


def dados_potencial():
    """Extras da página Bairros por bairro (faixas de idade e massa de renda do Censo 2022, endereços do CNEFE por tipo). O resto da
    página vem de dados, emprego e territorial. Grava-se com manage.py carregar_potencial."""
    r = m.ResumoCidade.objects.filter(chave='potencial').first()
    return r.dados if r else {}


CONSTRUTORES = {'dados': ('DADOS', dados_mapa), 'territorial': ('TERRITORIAL', dados_territorial),
                'emprego': ('EMPREGO', dados_emprego), 'setores': ('SETORES', dados_setores),
                'potencial': ('POTENCIAL', dados_potencial)}


def js(arquivo):
    """Texto do .js de um dos três conjuntos, com cache até a próxima carga."""
    import json
    chave = f'js:{arquivo}'
    texto = cache.get(chave)
    if texto is None:
        nome, construtor = CONSTRUTORES[arquivo]
        texto = f'window.{nome} = ' + json.dumps(construtor(), ensure_ascii=False, separators=(',', ':')) + ';\n'
        cache.set(chave, texto, None)
    return texto
