"""Extrai os agregados do painel público de Transparência Ativa de ISS da SMF."""
import json
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import requests
from django.conf import settings

from .fontes import DownloadError, TIMEOUT, nova_sessao

PORTAL = 'https://transparencia.portoalegre.rs.gov.br/receitas/transparencia-ativa-iss'
API = 'https://wabi-north-europe-api.analysis.windows.net/public/reports'
CHAVE_PUBLICA = 'e965c748-a269-48f9-b92a-e7cc4c10f9ff'
LIMITE = 10000
MESES = {nome: numero for numero, nome in enumerate(
    'Janeiro Fevereiro Março Abril Maio Junho Julho Agosto Setembro Outubro Novembro Dezembro'.split(), 1)}
PAGAMENTOS = 'ta_iss pagamento_subitem'
SERVICOS = 'ta_iss lista_serv'
TIPOS = 'tipo_iss'


def arquivo():
    return Path(settings.FONTES_DIR) / 'iss' / 'arrecadacao.json'


def ler():
    dados = json.loads(arquivo().read_text(encoding='utf-8'))
    versao = dados['versao']
    if not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', dados['competencia']):
        raise ValueError('Competência de ISS inválida.')
    if not isinstance(versao, list) or len(versao) != 2 or not all(isinstance(v, str) for v in versao):
        raise ValueError('Versão de ISS inválida.')
    date.fromisoformat(dados['gerada_em'])
    for bloco in ('anual', 'mensal', 'mensal_por_subitem', 'por_bairro', 'por_tipo_recolhimento'):
        if not isinstance(dados[bloco], list) or not dados[bloco]:
            raise ValueError(f'Bloco de ISS ausente ou inválido: {bloco}.')
    return dados


def _consultar(sessao, metodo, sufixo, **kwargs):
    headers = {
        'X-PowerBI-ResourceKey': CHAVE_PUBLICA,
        'ActivityId': str(uuid4()),
        'RequestId': str(uuid4()),
    }
    try:
        with sessao.request(metodo, f'{API}/{sufixo}', headers=headers, timeout=TIMEOUT,
                            allow_redirects=False, **kwargs) as resposta:
            if resposta.status_code != 200:
                raise DownloadError(f'O painel de ISS respondeu HTTP {resposta.status_code}.')
            return resposta.json(parse_float=Decimal)
    except requests.RequestException as erro:
        raise DownloadError('Falha ao consultar o painel público de ISS.') from erro


def _coluna(fonte, propriedade):
    return {'Column': {'Expression': {'SourceRef': {'Source': fonte}}, 'Property': propriedade}}


def _consulta(colunas, *, extra=None, ano=None):
    origens = [{'Name': 't', 'Entity': PAGAMENTOS, 'Type': 0}]
    if extra:
        origens.append({'Name': 'd', 'Entity': extra, 'Type': 0})
    valor = {'Aggregation': {'Expression': _coluna('t', 'val_iss'), 'Function': 0}}
    selecao = [{**expressao, 'Name': nome} for nome, expressao in colunas]
    selecao.append({**valor, 'Name': 'arrecadacao'})
    consulta = {'Version': 2, 'From': origens, 'Select': selecao}
    if ano is not None:
        consulta['Where'] = [{'Condition': {'Comparison': {
            'ComparisonKind': 0, 'Left': _coluna('t', 'Ano'),
            'Right': {'Literal': {'Value': f'{ano}L'}},
        }}}]
    return {'Commands': [{'SemanticQueryDataShapeCommand': {
        'Query': consulta,
        'Binding': {
            'Primary': {'Groupings': [{'Projections': list(range(len(selecao)))}]},
            'DataReduction': {'DataVolume': 4, 'Primary': {'Top': {'Count': LIMITE}}},
            'Version': 1,
        },
        'ExecutionMetricsKind': 1,
    }}]}


def _linhas(resultado):
    """Abre as linhas e os dicionários do formato comprimido do Power BI."""
    dados = resultado['result']['data']
    nomes = [campo['Value'] for campo in dados['descriptor']['Select']]
    conjuntos = dados['dsr']['DS']
    conjunto, = conjuntos
    registros = conjunto['PH'][0]['DM0']
    if not registros or len(registros) >= LIMITE or conjunto.get('Msg'):
        raise DownloadError('O painel de ISS retornou uma consulta vazia, limitada ou com avisos.')
    dicionarios = conjunto.get('ValueDicts', {})
    esquema = []
    anteriores = {}
    for registro in registros:
        esquema = registro.get('S', esquema)
        valores = iter(registro.get('C', []))
        linha = {}
        for i, campo in enumerate(esquema):
            nome = campo['N']
            if registro.get('R', 0) & (1 << i):
                valor = anteriores[nome]
            elif registro.get('Ø', 0) & (1 << i):
                valor = None
            else:
                try:
                    valor = next(valores)
                except StopIteration as erro:
                    raise DownloadError('O painel de ISS retornou uma linha incompleta.') from erro
                if 'DN' in campo and type(valor) is int:
                    valor = dicionarios[campo['DN']][valor]
            linha[nome] = valor
        anteriores = linha
        yield [linha[nome] for nome in nomes]


def _consultas(sessao, modelo, relatorio, consultas):
    contexto = {'DatasetId': modelo['dbName'], 'Sources': [{'ReportId': relatorio}]}
    corpo = {'version': '1.0.0', 'modelId': modelo['id'], 'queries': [
        {'Query': consulta, 'QueryId': '', 'ApplicationContext': contexto}
        for consulta in consultas
    ]}
    resultados = _consultar(sessao, 'POST', 'querydata?synchronous=true', json=corpo)['results']
    if len(resultados) != len(consultas):
        raise DownloadError('O painel de ISS respondeu com consultas faltando.')
    return [list(_linhas(resultado)) for resultado in resultados]


def _centavos(valor):
    centavos = Decimal(valor) * 100
    if centavos != centavos.to_integral_value():
        raise DownloadError('O painel de ISS retornou um valor com fração de centavo.')
    return int(centavos)


def _agregados(sessao, modelo, relatorio, progresso):
    ano_coluna = ('ano', _coluna('t', 'Ano'))
    bairro_coluna = ('bairro', _coluna('t', 'bairro_prestador'))
    anos, bairros, tipos, bairros_itens = _consultas(sessao, modelo, relatorio, [
        _consulta([ano_coluna]),
        _consulta([bairro_coluna]),
        _consulta([('tipo', _coluna('d', 'nome')), ('descricao', _coluna('d', 'descrição'))], extra=TIPOS),
        _consulta([bairro_coluna, ('item', _coluna('d', 'item_e_des'))], extra=SERVICOS),
    ])
    anual = {ano: _centavos(valor) for ano, valor in anos}
    por_bairro = [[bairro, _centavos(valor)] for bairro, valor in bairros]
    por_tipo = [[tipo, descricao, _centavos(valor)] for tipo, descricao, valor in tipos]
    total = sum(anual.values())
    if sum(linha[-1] for linha in por_bairro) != total or sum(linha[-1] for linha in por_tipo) != total:
        raise DownloadError('Os totais de ISS por bairro ou tipo divergem da série anual.')
    por_bairro_item = []
    totais_itens = defaultdict(int)
    for bairro, rotulo, valor in bairros_itens:
        centavos = _centavos(valor)
        totais_itens[bairro] += centavos
        codigo, _, descricao = (rotulo or '').partition(' - ')
        por_bairro_item.append([bairro, codigo, descricao, centavos])
    if dict(por_bairro) != dict(totais_itens):
        raise DownloadError('Os valores de ISS por item de serviço divergem dos totais por bairro.')

    mensal = defaultdict(int)
    subitens = {}
    mes_coluna = ('mes', {'HierarchyLevel': {'Expression': {'Hierarchy': {
        'Expression': {'SourceRef': {'Source': 't'}}, 'Hierarchy': 'Ano Hierarquia',
    }}, 'Level': 'Mês'}})
    colunas = [ano_coluna, mes_coluna, ('subitem', _coluna('d', 'subitem_e_des'))]
    anos_ordenados = sorted(anual)
    for inicio in range(0, len(anos_ordenados), 4):
        lote = anos_ordenados[inicio:inicio + 4]
        consultas = [_consulta(colunas, extra=SERVICOS, ano=ano) for ano in lote]
        for ano, linhas in zip(lote, _consultas(sessao, modelo, relatorio, consultas), strict=True):
            soma = 0
            for ano_linha, mes, rotulo, valor in linhas:
                competencia = f'{ano_linha:04d}-{MESES[mes]:02d}'
                codigo, _, descricao = (rotulo or '').partition(' - ')
                chave = (competencia, codigo)
                if ano_linha != ano or chave in subitens:
                    raise DownloadError(f'Período incorreto ou subitem duplicado na consulta de ISS de {ano}.')
                centavos = _centavos(valor)
                subitens[chave] = [descricao, centavos]
                mensal[competencia] += centavos
                soma += centavos
            if soma != anual[ano]:
                raise DownloadError(f'Os totais por subitem divergem da série anual de ISS de {ano}.')
        progresso(f'  Subitens de ISS conferidos: {lote[0]} a {lote[-1]}.')

    return {
        'anual': sorted(anual.items()),
        'mensal': sorted(mensal.items()),
        'mensal_por_subitem': [[*chave, *valores] for chave, valores in sorted(subitens.items())],
        'por_bairro': por_bairro,
        'por_bairro_item': por_bairro_item,
        'por_tipo_recolhimento': por_tipo,
        'competencia': max(mensal),
    }


def baixar(progresso):
    destino = arquivo()
    try:
        with nova_sessao() as sessao:
            metadados = _consultar(sessao, 'GET', f'{CHAVE_PUBLICA}/modelsAndExploration?preferReadOnlySession=true')
            modelo, = metadados['models']
            gerada_em = date.fromisoformat(modelo['LastRefreshTime'][:10]).isoformat()
            versao = [modelo['packageVersion'], modelo['LastRefreshTime']]
            try:
                dados_locais = ler()
            except (FileNotFoundError, KeyError, TypeError, ValueError):
                dados_locais = {}
            if dados_locais.get('versao') == versao and dados_locais.get('por_bairro_item'):
                progresso('  ISS: a edição atual já foi baixada.')
                return dados_locais['competencia']
            relatorio = metadados['exploration']['report']['objectId']
            dados = _agregados(sessao, modelo, relatorio, progresso)
    except (KeyError, IndexError, TypeError, ValueError) as erro:
        raise DownloadError('A estrutura da resposta do painel público de ISS mudou ou está incompleta.') from erro

    dados.update(versao=versao, gerada_em=gerada_em, fonte=PORTAL)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = NamedTemporaryFile(mode='w', encoding='utf-8', dir=destino.parent, delete=False)
    parcial = Path(temporario.name)
    try:
        with temporario:
            json.dump(dados, temporario, ensure_ascii=False, separators=(',', ':'))
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)
    return dados['competencia']
