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
            'idade_media_empresas': b.idade_media_empresas}})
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
            'sai': [s.saidas for s in ss], 'mei': [s.mei for s in ss], 'mei_ab': [s.mei_aberturas for s in ss],
            'mei_sai': [s.mei_saidas for s in ss], 'sn': [s.simples for s in ss], 'idade': b.pan_idade,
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
        v = {'vinculos': e.vinculos, 'estabelecimentos': e.estabelecimentos, 'media': e.remuneracao_media}
        bairros[e.bairro.codigo] = {k: x for k, x in v.items() if x is not None}
    return {
        **meta,
        'perfil': {k: par(k) for k in ('sexo', 'faixa_etaria', 'escolaridade', 'tempo_emprego')},
        'remuneracao': {
            'resumo': m.ResumoCidade.objects.get(chave='remuneracao').dados,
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
        },
        'bairros': bairros,
    }


CONSTRUTORES = {'dados': ('DADOS', dados_mapa), 'territorial': ('TERRITORIAL', dados_territorial),
                'emprego': ('EMPREGO', dados_emprego)}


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
