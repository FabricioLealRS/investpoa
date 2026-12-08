"""Carga dos dados agregados no banco, a partir dos .js gerados por extracao/gerar_*.py."""
import json
from datetime import date, datetime
from pathlib import Path

from django.core.cache import cache
from django.db import transaction

from . import models as m

ARQUIVOS = {'dados': 'DADOS', 'territorial': 'TERRITORIAL', 'emprego': 'EMPREGO'}


def ler_js(caminho):
    texto = Path(caminho).read_text(encoding='utf-8')
    return json.loads(texto[texto.index('=') + 1:].strip().rstrip(';'))


def _data(txt):
    for formato in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(txt, formato).date()
        except (TypeError, ValueError):
            pass
    return None


def _edicao(fonte, referencia, descricao='', gerada_em=None):
    m.EdicaoDados.objects.update_or_create(
        fonte=fonte, defaults={'referencia': str(referencia), 'descricao': descricao, 'gerada_em': _data(gerada_em)})


def _resumo(chave, dados):
    m.ResumoCidade.objects.update_or_create(chave=chave, defaults={'dados': dados})


def carregar_mapa(d):
    r = d['resumo']
    _resumo('mapa', r)
    _resumo('portes', d['portes'])
    _resumo('mascara', d['mascara'])
    _edicao('cnpj', r['competencia_cnpj'], 'Estabelecimentos ativos', r['gerado_em'])
    if r.get('malha_bairros'):
        _edicao('malha', r['malha_bairros']['referencia'], r['malha_bairros']['descricao'], r['gerado_em'])
    _edicao('censo', '2022', 'Censo 2022, por setor censitário, rateado por área', r['gerado_em'])

    for ordem, (letra, nome) in enumerate(d['secoes'].items()):
        m.Secao.objects.update_or_create(letra=letra, defaults={'nome': nome, 'ordem': ordem})
    atividades = {a.codigo: a for a in m.Atividade.objects.all()}
    novas = [m.Atividade(codigo=c, descricao=t) for c, t in d['cnaes'].items() if c not in atividades]
    m.Atividade.objects.bulk_create(novas)
    for c, t in d['cnaes'].items():
        if c in atividades and atividades[c].descricao != t:
            atividades[c].descricao = t
            atividades[c].save(update_fields=['descricao'])
    atividades = {a.codigo: a for a in m.Atividade.objects.all()}

    bairros = {}
    for f in d['bairros']['features']:
        p = f['properties']
        b, _ = m.Bairro.objects.update_or_create(codigo=p['codigo'], defaults={
            'nome': p['nome'], 'area_km2': p['area_km2'], 'geometria': f['geometry'],
            'populacao': p['populacao'], 'domicilios': p['domicilios'], 'renda_media': p['renda_media'],
            'pct_20a59': p['pct_20a59'], 'ativas': p['ativas'], 'aberturas_12m': p['aberturas_12m'],
            'idade_media_empresas': p['idade_media_empresas'], 'portes': p['portes'], 'secoes': p['secoes'],
            'atividades_top': p['atividades']})
        bairros[b.codigo] = b

    m.EmpresasBairroAtividade.objects.all().delete()
    linhas = []
    for cod, por_cnae in d['atividades_bairro'].items():
        for cnae, n in por_cnae.items():
            if cnae not in atividades:
                atividades[cnae] = m.Atividade.objects.create(codigo=cnae, descricao='Sem descrição na tabela da CNAE')
            linhas.append(m.EmpresasBairroAtividade(bairro=bairros[cod], atividade=atividades[cnae], ativas=n))
    m.EmpresasBairroAtividade.objects.bulk_create(linhas, batch_size=5000)
    return len(bairros), len(linhas)


def carregar_panorama(t):
    _resumo('panorama', {k: t[k] for k in ('gerado_em', 'competencia', 'anos', 'cap_teto')})
    _edicao('cnpj', t['competencia'], 'Estabelecimentos, série anual', t['gerado_em'])
    anos = t['anos']
    bairros = {b.codigo: b for b in m.Bairro.objects.all()}
    m.SerieEmpresasAno.objects.all().delete()
    linhas = []
    for x in t['bairros']:
        b = bairros[x['c']]
        b.pan_idade, b.pan_portes, b.pan_secoes = x['idade'], x['portes'], x['secoes']
        b.pan_idade_media, b.capital_mediano, b.capital_ajustado = x['idade_media'], x['cap_med'], x['cap_aj']
        b.save(update_fields=['pan_idade', 'pan_portes', 'pan_secoes', 'pan_idade_media', 'capital_mediano', 'capital_ajustado'])
        for i, ano in enumerate(anos):
            linhas.append(m.SerieEmpresasAno(
                bairro=b, ano=ano, ativas=x['est'][i], aberturas=x['ab'][i], saidas=x['sai'][i], mei=x['mei'][i],
                mei_aberturas=x['mei_ab'][i], mei_saidas=x['mei_sai'][i], simples=x['sn'][i]))
    m.SerieEmpresasAno.objects.bulk_create(linhas)
    return len(t['bairros']), len(linhas)


DISTRIBUICOES = [('sexo', ('perfil', 'sexo')), ('faixa_etaria', ('perfil', 'faixa_etaria')),
                 ('escolaridade', ('perfil', 'escolaridade')), ('tempo_emprego', ('perfil', 'tempo_emprego')),
                 ('faixas_sm', ('remuneracao', 'faixas_sm'))]


def carregar_emprego(e):
    ano = e['ano_rais']
    _resumo('emprego', {k: e[k] for k in ('gerado_em', 'ano_rais', 'vinculos_ativos', 'estabelecimentos')})
    _resumo('remuneracao', e['remuneracao']['resumo'])
    _edicao('rais', ano, 'Vínculos ativos em 31/12', e['gerado_em'])
    meses = e['caged']['meses']
    _edicao('caged', meses[-1][0] if meses else '', 'Admissões e desligamentos por mês', e['gerado_em'])

    m.DistribuicaoCidade.objects.all().delete()
    linhas = []
    for tipo, caminho in DISTRIBUICOES:
        for ordem, (rotulo, valor) in enumerate(e[caminho[0]][caminho[1]]):
            linhas.append(m.DistribuicaoCidade(tipo=tipo, ordem=ordem, rotulo=rotulo, valor=valor))
    for ordem, (rotulo, media, mediana) in enumerate(e['remuneracao']['por_sexo']):
        linhas.append(m.DistribuicaoCidade(tipo='rem_sexo', ordem=ordem, rotulo=rotulo, valor=media, valor2=mediana))
    for ordem, (rotulo, media) in enumerate(e['remuneracao']['por_tempo']):
        linhas.append(m.DistribuicaoCidade(tipo='rem_tempo', ordem=ordem, rotulo=rotulo, valor=media))
    m.DistribuicaoCidade.objects.bulk_create(linhas)

    setores = {}
    for s, _, n in e['vinculos_setor']:
        setores.setdefault(s, {})['vinculos'] = n
    for s, _, n, media, mediana in e['remuneracao']['por_setor']:
        setores.setdefault(s, {}).update(rem_vinculos=n, rem_media=media, rem_mediana=mediana)
    for s, _, adm, desl in e['caged']['setores_12m']:
        setores.setdefault(s, {}).update(caged_admissoes_12m=adm, caged_desligamentos_12m=desl)
    secoes = {x.letra: x for x in m.Secao.objects.all()}
    m.SetorEmprego.objects.all().delete()
    m.SetorEmprego.objects.bulk_create([m.SetorEmprego(secao=secoes[s], **v) for s, v in setores.items()])

    m.MovimentoCaged.objects.all().delete()
    m.MovimentoCaged.objects.bulk_create([m.MovimentoCaged(mes=a, admissoes=b, desligamentos=c) for a, b, c in meses])

    bairros = {b.codigo: b for b in m.Bairro.objects.all()}
    m.EmpregoBairro.objects.all().delete()
    linhas = [m.EmpregoBairro(bairro=bairros[cod], ano=ano, vinculos=v.get('vinculos'),
                              estabelecimentos=v.get('estabelecimentos'), remuneracao_media=v.get('media'))
              for cod, v in e['bairros'].items() if cod in bairros]
    m.EmpregoBairro.objects.bulk_create(linhas)
    return len(linhas)


@transaction.atomic
def carregar(pasta):
    """Lê dados.js, territorial.js e emprego.js de `pasta` e grava tudo no banco (substitui o que havia)."""
    pasta = Path(pasta)
    d = ler_js(pasta / 'dados.js')
    t = ler_js(pasta / 'territorial.js')
    e = ler_js(pasta / 'emprego.js')
    resultado = {}
    resultado['mapa'] = carregar_mapa(d)
    resultado['panorama'] = carregar_panorama(t)
    resultado['emprego'] = carregar_emprego(e)
    cache.clear()
    return resultado
