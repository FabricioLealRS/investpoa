"""Recortes do ISS para os painéis públicos do InvestPOA."""
import unicodedata
from collections import Counter, defaultdict
from datetime import date

from . import models as m


def _indice(competencia):
    ano, mes = map(int, competencia.split('-'))
    return ano * 12 + mes - 1


def _competencia(indice):
    ano, mes = divmod(indice, 12)
    return f'{ano:04d}-{mes + 1:02d}'


def _conjuntura(dados):
    mensal = {_indice(mes): valor for mes, valor in dados['mensal']}
    inicio, fim = min(mensal), _indice(dados['competencia'])

    def soma(de, ate):
        valores = [mensal.get(i) for i in range(de, ate + 1)]
        return sum(valores) if all(v is not None for v in valores) else None

    def reais(valor):
        return None if valor is None else valor / 100

    serie = [
        [_competencia(i), reais(mensal.get(i)), reais(soma(i - 11, i))]
        for i in range(inicio, fim + 1)
    ]
    acumulado, anterior = soma(fim - 11, fim), soma(fim - 23, fim - 12)
    return {
        'competencia': dados['competencia'],
        'serie': serie,
        'acumulado': reais(acumulado),
        'variacao': 100 * (acumulado - anterior) / anterior if acumulado is not None and anterior else None,
    }


def _setores(dados):
    fim = _indice(dados['competencia'])
    meses = fim % 12 + 1
    ano = fim // 12
    inicio = fim - meses + 1
    cobertura = {_indice(competencia) for competencia, _ in dados['mensal']}
    comparados = set(range(inicio, fim + 1)) | set(range(inicio - 12, fim - 11))
    if not comparados.issubset(cobertura):
        return None

    totais = defaultdict(Counter)
    descricoes = {}
    for competencia, codigo, descricao, valor in dados['mensal_por_subitem']:
        indice = _indice(competencia)
        if indice in comparados:
            totais[codigo][indice // 12] += valor
            descricoes[codigo] = descricao

    linhas = []
    for codigo, total in totais.items():
        atual, anterior = total[ano], total[ano - 1]
        linhas.append({
            'codigo': codigo, 'descricao': descricoes[codigo] or 'Subitem sem identificação',
            'atual': atual / 100, 'anterior': anterior / 100, 'diferenca': (atual - anterior) / 100,
        })
    linhas.sort(key=lambda linha: (linha['diferenca'], linha['codigo']))
    altas = [linha for linha in reversed(linhas) if linha['diferenca'] > 0][:5]
    quedas = [linha for linha in linhas if linha['diferenca'] < 0][:5]
    return {'fim': date(ano, meses, 1), 'ano_anterior': ano - 1, 'linhas': altas + quedas}


def _nome_bairro(nome):
    return ''.join(c for c in unicodedata.normalize('NFKD', nome.casefold()) if c.isalnum())


def _codigos_bairros():
    # Nomes do painel de ISS que correspondem a um bairro da malha usada no InvestPOA.
    aliases = {'passopedras': 'passodaspedras', 'saojose': 'vilasaojose'}
    codigos = {_nome_bairro(nome): codigo for codigo, nome in m.Bairro.objects.values_list('codigo', 'nome')}
    for grafia, oficial in aliases.items():
        if oficial in codigos:
            codigos.setdefault(grafia, codigos[oficial])
    return codigos


def _bairros(dados, codigos=None):
    if codigos is None:
        codigos = _codigos_bairros()
    valores = Counter()
    for nome, total in dados['por_bairro']:
        if nome:
            codigo = codigos.get(_nome_bairro(nome))
            if codigo is not None:
                valores[codigo] += total
    return {
        'inicio': min(mes for mes, _ in dados['mensal']),
        'competencia': dados['competencia'],
        'total': sum(valor for _, valor in dados['anual']) / 100,
        'valores': {codigo: valor / 100 for codigo, valor in valores.items()},
    }


def _mapa(dados):
    codigos = _codigos_bairros()
    resultado = _bairros(dados, codigos)
    nomes = {}
    valores = defaultdict(Counter)
    for nome, item, descricao, valor in dados.get('por_bairro_item', []):
        codigo = codigos.get(_nome_bairro(nome)) if nome else None
        if item and codigo:
            nomes[item] = descricao
            valores[item][codigo] += valor
    resultado['servicos'] = [
        {'codigo': item, 'nome': nomes[item], 'valores': {c: v / 100 for c, v in valores[item].items()}}
        for item in sorted(valores)
    ]
    # Sugestões de grupos de serviços para atividades próximas. Uma CNAE não determina o serviço da nota.
    resultado['grupos_relacionados'] = {
        '62': '01', '631': '01', '55': '09', '75': '05', '85': '08', '86': '04',
        '9602': '06', '9313': '06',
    }
    return resultado


RECORTES = {'conjuntura': _conjuntura, 'setores': _setores, 'bairros': _bairros, 'mapa': _mapa}


def para_pagina(nome):
    resumo = m.ResumoCidade.objects.filter(chave='iss').first()
    return RECORTES[nome](resumo.dados) if resumo else None


def para_telao():
    resumo = m.ResumoCidade.objects.filter(chave='iss').first()
    if not resumo:
        return None
    conjuntura = _conjuntura(resumo.dados)
    bairros = _bairros(resumo.dados)
    return {
        **conjuntura,
        'serie': conjuntura['serie'][-24:],
        'bairros': bairros['valores'],
        'inicio': bairros['inicio'],
    }
