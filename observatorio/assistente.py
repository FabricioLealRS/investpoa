"""Rê, a assistente do InvestPOA. Liga o roteador ao Django: indicadores lidos do banco, cota diária e registro de uso em UsoAssistente.

Variáveis do .env (todas opcionais):
  ANTHROPIC_API_KEY                 sem ela, a camada 3 fica desligada
  INVESTPOA_MODELO_CLAUDE           padrão claude-sonnet-5-5
  INVESTPOA_MODELO_ABERTO_URL / _MODELO / _KEY   servidor compatível com a API da OpenAI (Ollama, vLLM)
  INVESTPOA_LIMITE_CLAUDE           consultas por usuário e dia (padrão 10)
  INVESTPOA_TETO_CLAUDE             consultas do site inteiro por dia (padrão 200)
"""
import hashlib
import logging
import os
import threading

from django.core.cache import cache
from django.db.models import Max, Sum
from django.utils import timezone

from . import models as m
from .compreensao import carregar_definicoes
from .roteador import (Camada, ClaudeAPI, Dado, Indicador, ModeloAbertoHTTP, Parametros, Roteador)

log = logging.getLogger('investpoa.assistente')

FONTES = {'cnpj': 'Cadastro CNPJ (Receita Federal)', 'censo': 'Censo 2022 (IBGE)', 'rais': 'RAIS (MTE)', 'caged': 'Novo CAGED (MTE)'}


def _int(nome, padrao):
    try:
        return int(os.environ.get(nome, padrao))
    except ValueError:
        return padrao


# --------------------------------------------------------------------------- cota e registro

class CotaBanco:
    """Cota por usuário/dia e teto do site/dia, contados em UsoAssistente (vale para todos os workers)."""

    def __init__(self):
        self.limites = {Camada.CLAUDE: _int('INVESTPOA_LIMITE_CLAUDE', 10)}
        self.tetos = {Camada.CLAUDE: _int('INVESTPOA_TETO_CLAUDE', 200)}

    def reservar(self, usuario_id, camada):
        hoje = timezone.localdate()
        linha = m.UsoAssistente.objects.create(usuario=usuario_id, dia=hoje, camada=int(camada), motivo='reserva')
        base = m.UsoAssistente.objects.filter(dia=hoje, camada=int(camada))
        # Cria primeiro e confere depois: duas requisições simultâneas não passam juntas do limite.
        if base.filter(usuario=usuario_id).count() > self.limites[camada] or base.count() > self.tetos[camada]:
            linha.delete()
            return False
        return True

    def devolver(self, usuario_id, camada):
        ultima = (m.UsoAssistente.objects.filter(usuario=usuario_id, dia=timezone.localdate(),
                                                 camada=int(camada), motivo='reserva')
                  .order_by('-id').first())
        if ultima:
            ultima.delete()


def registrar_uso(resposta, usuario_id):
    dados = dict(camada=int(resposta.camada), motivo=resposta.motivo[:200], ms=int(resposta.ms),
                 tokens_in=resposta.tokens_in, tokens_out=resposta.tokens_out)
    hoje = timezone.localdate()
    if resposta.camada >= Camada.CLAUDE and usuario_id:
        # Completa a linha da reserva (que já conta na cota) em vez de criar outra.
        reserva = m.UsoAssistente.objects.filter(usuario=usuario_id, dia=hoje, camada=int(resposta.camada),
                                                 motivo='reserva').order_by('-id').first()
        if reserva:
            m.UsoAssistente.objects.filter(pk=reserva.pk).update(**dados)
            return
    m.UsoAssistente.objects.create(usuario=usuario_id or '', dia=hoje, **dados)


# --------------------------------------------------------------------------- indicadores

def _versao():
    """Muda a cada carga de dados; invalida o cache das consultas."""
    v = cache.get('assistente:versao')
    if v is None:
        ultima = m.EdicaoDados.objects.aggregate(u=Max('carregada_em'))['u']
        v = ultima.isoformat() if ultima else 'sem-dados'
        cache.set('assistente:versao', v, 60)
    return v


def _edicao(fonte):
    e = m.EdicaoDados.objects.filter(fonte=fonte).first()
    if not e:
        return FONTES[fonte], '', ''
    return FONTES[fonte], e.referencia, e.gerada_em.strftime('%d/%m/%Y') if e.gerada_em else ''


def _dado(valor, unidade, fonte, periodo=None, nota=''):
    """None (sem informação) continua None; nunca vira zero."""
    if valor is None:
        return None
    nome, ref, gerada = _edicao(fonte)
    return Dado(valor, (unidade + nota).strip(), nome, gerada, periodo or ref)


def _bairro(p):
    return m.Bairro.objects.filter(nome=p.bairro).first()


def _soma(campo):
    return m.Bairro.objects.exclude(**{campo: None}).aggregate(s=Sum(campo))['s']


def _resumo(chave):
    r = m.ResumoCidade.objects.filter(chave=chave).first()
    return r.dados if r else {}


def _campo_bairro(campo, unidade, fonte, soma_cidade=False, chave_cidade=None):
    """Indicador que vem de uma coluna de Bairro; na cidade usa o resumo ou, se pedido, a soma dos bairros."""
    def consulta(p):
        if p.bairro:
            b = _bairro(p)
            return _dado(getattr(b, campo) if b else None, unidade, fonte)
        if chave_cidade:
            return _dado(_resumo(chave_cidade[0]).get(chave_cidade[1]), unidade, fonte)
        if soma_cidade:
            return _dado(_soma(campo), unidade, fonte, nota=' (soma dos bairros)')
        return None
    return consulta


def _serie(campo):
    """Empresas ativas / aberturas em um ano do panorama."""
    def consulta(p):
        qs = m.SerieEmpresasAno.objects.filter(ano=p.ano)
        if p.bairro:
            qs = qs.filter(bairro__nome=p.bairro)
        valor = qs.aggregate(s=Sum(campo))['s']
        return _dado(valor, 'empresas', 'cnpj', periodo=str(p.ano),
                     nota='' if p.bairro else ' (soma dos bairros)')
    return consulta


def _empresas_ativas(p):
    if p.ano:
        return _serie('ativas')(p)
    if p.bairro:
        return _campo_bairro('ativas', 'empresas ativas', 'cnpj')(p)
    return _dado(_resumo('mapa').get('total_ativas'), 'empresas ativas', 'cnpj')


def _aberturas(p):
    if p.ano:
        return _serie('aberturas')(p)
    return _campo_bairro('aberturas_12m', 'aberturas', 'cnpj', soma_cidade=True)(p)


def _por_mil(p):
    if p.bairro:
        b = _bairro(p)
        if b and b.ativas is not None and b.populacao:
            return _dado(round(1000 * b.ativas / b.populacao, 1), 'empresas por mil moradores', 'cnpj')
        return None
    r = _resumo('mapa')
    if r.get('total_ativas') is not None and r.get('populacao'):
        return _dado(round(1000 * r['total_ativas'] / r['populacao'], 1), 'empresas por mil moradores', 'cnpj')
    return None


def _emprego_bairro(campo, unidade):
    def consulta(p):
        if p.bairro:
            e = (m.EmpregoBairro.objects.filter(bairro__nome=p.bairro).exclude(**{campo: None})
                 .order_by('-ano').first())
            return _dado(getattr(e, campo) if e else None, unidade, 'rais', periodo=str(e.ano) if e else None)
        return None
    return consulta


def _vinculos(p):
    if p.bairro:
        return _emprego_bairro('vinculos', 'vínculos')(p)
    return _dado(_resumo('emprego').get('vinculos_ativos'), 'vínculos formais', 'rais',
                 periodo=str(_resumo('emprego').get('ano_rais') or ''))


def _remuneracao(p):
    if p.bairro:
        return _emprego_bairro('remuneracao_media', 'R$')(p)
    return _dado(_resumo('remuneracao').get('media'), 'R$', 'rais')


MESES_ABREV = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def _mes_txt(ano_mes):
    """'2026-10' -> 'out/2026'."""
    try:
        a, mes = ano_mes.split('-')
        return f'{MESES_ABREV[int(mes) - 1]}/{a}'
    except (AttributeError, ValueError, IndexError):
        return str(ano_mes or '')


def _ocupacoes(p):
    """As ocupações (CBO) que mais contrataram em Porto Alegre nos últimos 12 meses: lista de [nome, admissões, salário mediano].
    O CAGED por ocupação só existe para a cidade inteira, então o bairro não muda o resultado."""
    r = m.ResumoCidade.objects.filter(chave='caged_ocupacoes').first()
    if not r or not r.dados.get('ocupacoes'):
        return None
    nomes = (m.ResumoCidade.objects.filter(chave='cbo_nomes').first() or m.ResumoCidade(dados={})).dados.get('nomes', {})
    itens = [[nomes.get(o[0]) or f'Ocupação CBO {o[0][:4]}-{o[0][4:]}', o[1], o[3]] for o in r.dados['ocupacoes'][:10]]
    periodo = f"{_mes_txt(r.dados.get('inicio'))} a {_mes_txt(r.dados.get('fim'))}"
    nome, _, gerada = _edicao('caged')
    return Dado(itens, 'admissões', nome, gerada, periodo)


def dados_ocupacoes():
    """Para a Rê: contratações, desligamentos e salário mediano de entrada (CAGED, 12 meses) por ocupação da CBO,
    só para a cidade inteira. Usa a lista completa quando carregada; senão, as ocupações que mais contrataram."""
    chave = 'assistente:' + hashlib.md5(f'{_versao()}|ocupacoes'.encode()).hexdigest()
    achado = cache.get(chave)
    if achado is not None:
        return achado[0]
    todas = _resumo('caged_ocupacoes_todas')
    completo = bool(todas.get('ocupacoes'))
    base = todas if completo else _resumo('caged_ocupacoes')
    nomes = _resumo('cbo_nomes').get('nomes') or {}
    dados = None
    if base.get('ocupacoes') and nomes:
        nome_fonte, _, gerada = _edicao('caged')
        dados = {'nomes': nomes, 'linhas': {o[0]: [o[1], o[2], o[3]] for o in base['ocupacoes']},
                 'periodo': f"{_mes_txt(base.get('inicio'))} a {_mes_txt(base.get('fim'))}", 'completo': completo,
                 'n_carregadas': len(base['ocupacoes']),
                 'salario_cidade': _resumo('caged_setores').get('salario_admissao_cidade'),
                 'fonte': nome_fonte, 'atualizado_em': gerada}
    cache.set(chave, (dados,), 3600)
    return dados


def _empresas_setor(p):
    """Empresas ativas de uma seção da CNAE. Seção ausente num bairro com seções gravadas é zero; sem seções, sem informação."""
    if not p.setor:
        return None
    if p.bairro:
        b = _bairro(p)
        secoes = (b.secoes if b else None) or {}
        return _dado(secoes.get(p.setor, 0) if secoes else None, 'empresas ativas', 'cnpj')
    total, algum = 0, False
    for secoes in m.Bairro.objects.values_list('secoes', flat=True):
        if secoes:
            algum, total = True, total + (secoes.get(p.setor) or 0)
    return _dado(total if algum else None, 'empresas ativas', 'cnpj', nota=' (soma dos bairros)')


def _empregos_setor(p):
    if not p.setor:
        return None
    if p.bairro:
        e = m.EmpregoBairro.objects.filter(bairro__nome=p.bairro).exclude(secoes={}).order_by('-ano').first()
        if not e or not e.secoes:
            return None
        return _dado(e.secoes.get(p.setor, 0), 'vínculos', 'rais', periodo=str(e.ano))
    s = m.SetorEmprego.objects.filter(secao_id=p.setor).first()
    return _dado(s.vinculos if s else None, 'vínculos formais', 'rais', periodo=str(_resumo('emprego').get('ano_rais') or ''))


def _salario_setor(p):
    if not p.setor:
        return None
    s = m.SetorEmprego.objects.filter(secao_id=p.setor).first()
    return _dado(s.rem_media if s else None, 'R$', 'rais', periodo=str(_resumo('emprego').get('ano_rais') or ''))



# --------------------------------------------------------------------------- mais indicadores das telas

def _ultimo_ano_completo():
    """Último ano fechado da série do cadastro (o ano da edição ainda está em curso)."""
    comp = str(_resumo('panorama').get('competencia') or '')
    anos = sorted(set(m.SerieEmpresasAno.objects.values_list('ano', flat=True)))
    if not anos:
        return None
    corrente = int(comp[:4]) if comp[:4].isdigit() else anos[-1]
    fechados = [a for a in anos if a < corrente]
    return fechados[-1] if fechados else anos[-1]


def _serie_campo(campo, unidade, sempre_serie=False):
    """Campo de SerieEmpresasAno no ano pedido (ou no último ano completo); na cidade, soma dos bairros."""
    def consulta(p):
        ano = p.ano or _ultimo_ano_completo()
        if ano is None:
            return None
        qs = m.SerieEmpresasAno.objects.filter(ano=ano)
        if p.bairro:
            qs = qs.filter(bairro__nome=p.bairro)
        valor = qs.exclude(**{campo: None}).aggregate(s=Sum(campo))['s']
        return _dado(valor, unidade, 'cnpj', periodo=str(ano), nota='' if p.bairro else ' (soma dos bairros)')
    return consulta


def _mei(p):
    """MEI ativos: no ano pedido pela série; senão, a edição atual (MEI de negócio próprio + de serviço a empresas)."""
    if p.ano:
        return _serie_campo('mei', 'MEI ativos')(p)
    if p.bairro:
        b = _bairro(p)
        if not b or b.mei_negocio is None or b.mei_servico is None:
            return None
        return _dado(b.mei_negocio + b.mei_servico, 'MEI ativos', 'cnpj')
    qs = m.Bairro.objects.exclude(mei_negocio=None).exclude(mei_servico=None)
    s = qs.aggregate(a=Sum('mei_negocio'), b=Sum('mei_servico'))
    return _dado((s['a'] or 0) + (s['b'] or 0) if s['a'] is not None else None, 'MEI ativos', 'cnpj', nota=' (soma dos bairros)')


def _pct_mei(p):
    mei, ativas = _mei(Parametros(bairro=p.bairro)), _empresas_ativas(Parametros(bairro=p.bairro))
    if not mei or not ativas or not ativas.valor:
        return None
    return _dado(round(100 * mei.valor / ativas.valor, 1), '%', 'cnpj')


def _porte(codigo, unidade):
    def consulta(p):
        if p.bairro:
            b = _bairro(p)
            return _dado((b.portes or {}).get(codigo, 0) if b and b.portes else None, unidade, 'cnpj')
        total, algum = 0, False
        for portes in m.Bairro.objects.values_list('portes', flat=True):
            if portes:
                algum, total = True, total + (portes.get(codigo) or 0)
        return _dado(total if algum else None, unidade, 'cnpj', nota=' (soma dos bairros)')
    return consulta


def _ultimos_12_caged():
    meses = list(m.MovimentoCaged.objects.order_by('-mes')[:12])
    if len(meses) < 12:
        return None
    return meses, f'{_mes_txt(meses[-1].mes)} a {_mes_txt(meses[0].mes)}'


def _caged_12m(tipo):
    def consulta(p):
        if p.setor:
            s = m.SetorEmprego.objects.filter(secao_id=p.setor).first()
            if not s or s.caged_admissoes_12m is None:
                return None
            adm, des = s.caged_admissoes_12m, s.caged_desligamentos_12m or 0
            cs = _resumo('caged_setores')
            periodo = f"{_mes_txt(cs.get('inicio'))} a {_mes_txt(cs.get('fim'))}" if cs.get('inicio') else ''
        else:
            u = _ultimos_12_caged()
            if not u:
                return None
            adm, des, periodo = sum(x.admissoes for x in u[0]), sum(x.desligamentos for x in u[0]), u[1]
        valor = {'saldo': adm - des, 'admissoes': adm, 'desligamentos': des}[tipo]
        unidade = {'saldo': 'empregos', 'admissoes': 'admissões', 'desligamentos': 'desligamentos'}[tipo]
        return _dado(valor, unidade, 'caged', periodo=periodo)
    return consulta


def _saldo_mes(p):
    ultimo = m.MovimentoCaged.objects.order_by('-mes').first()
    if not ultimo:
        return None
    return _dado(ultimo.admissoes - ultimo.desligamentos, 'empregos', 'caged', periodo=_mes_txt(ultimo.mes))


def _salario_admissao(p):
    cs = _resumo('caged_setores')
    valor = (cs.get('salario_admissao_secao') or {}).get(p.setor) if p.setor else cs.get('salario_admissao_cidade')
    periodo = f"{_mes_txt(cs.get('inicio'))} a {_mes_txt(cs.get('fim'))}" if cs.get('inicio') else ''
    return _dado(valor, 'R$', 'caged', periodo=periodo)


def _rem_cidade(chave, unidade='R$'):
    def consulta(p):
        return _dado(_resumo('remuneracao').get(chave), unidade, 'rais', periodo=str(_resumo('emprego').get('ano_rais') or ''))
    return consulta


def _empregadores(p):
    if p.bairro:
        return _emprego_bairro('estabelecimentos', 'empregadores')(p)
    e = _resumo('emprego')
    return _dado(e.get('empregadores'), 'empregadores', 'rais', periodo=str(e.get('ano_rais') or ''))


def _pct_publico(p):
    e = _resumo('emprego')
    if not e.get('vinculos_ativos') or e.get('vinculos_publicos') is None:
        return None
    return _dado(round(100 * e['vinculos_publicos'] / e['vinculos_ativos'], 1), '%', 'rais', periodo=str(e.get('ano_rais') or ''))


def _empregos_por_morador(p):
    def taxa(bairro):
        if bairro:
            b = m.Bairro.objects.filter(nome=bairro).first()
            e = m.EmpregoBairro.objects.filter(bairro__nome=bairro).exclude(vinculos=None).order_by('-ano').first()
            if not b or not e or not b.populacao or b.populacao < 500:
                return None, None
            return round(100 * e.vinculos / b.populacao, 1), str(e.ano)
        e, pop = _resumo('emprego'), _resumo('mapa').get('populacao')
        if not e.get('vinculos_ativos') or not pop:
            return None, None
        return round(100 * e['vinculos_ativos'] / pop, 1), str(e.get('ano_rais') or '')
    v, ano = taxa(p.bairro)
    return _dado(v, 'empregos por 100 moradores', 'rais', periodo=ano)


def _faixa_idade(indice, total_indices=(0, 1, 2, 3)):
    """Parte dos moradores numa faixa de idade (Censo), pelo bloco do retrato dos bairros."""
    def consulta(p):
        pot = _resumo('potencial').get('bairros') or {}
        if p.bairro:
            b = _bairro(p)
            linhas = [pot.get(b.codigo)] if b else []
        else:
            linhas = list(pot.values())
        soma = [0, 0, 0, 0]
        algum = False
        for x in linhas:
            if x and x.get('idade'):
                algum = True
                soma = [a + b for a, b in zip(soma, x['idade'])]
        tot = sum(soma[i] for i in total_indices)
        if not algum or not tot:
            return None
        return _dado(round(100 * soma[indice] / tot, 1), '%', 'censo')
    return consulta


def _enderecos(chave, unidade):
    def consulta(p):
        pot = _resumo('potencial').get('bairros') or {}
        if p.bairro:
            b = _bairro(p)
            x = pot.get(b.codigo) if b else None
            return _dado((x or {}).get('enderecos', {}).get(chave) if x else None, unidade, 'censo')
        vals = [x['enderecos'].get(chave) for x in pot.values() if x and x.get('enderecos')]
        return _dado(sum(v for v in vals if v) if vals else None, unidade, 'censo', nota=' (soma dos bairros)')
    return consulta


def _capital(p):
    if p.bairro:
        b = _bairro(p)
        return _dado(b.capital_mediano if b else None, 'R$', 'cnpj')
    return None


def indicadores_extras():
    I = Indicador
    MEI = 'É uma estimativa pela atividade registrada; parte dos MEI presta serviço contínuo a uma empresa.'
    return [
        I('mei', 'MEI ativos', ['mei', 'meis', 'empresas mei', 'microempreendedor', 'microempreendedores', 'microempreendedor individual',
                                'quantos mei', 'numero de mei'],
          _mei, aceita_ano=True, tipo='conta', proximo='pct_mei', definicao='tipos',
          modelo='Em {onde}, há {valor} MEI ativos{periodo}.|{onde} tem {valor} MEI ativos{periodo}.',
          pergunta='Quantos MEI ativos há em {onde}?', nota_bairro='O bairro é o do endereço do cadastro, e muitos MEI registram a casa do dono.'),
        I('pct_mei', 'Parte das empresas que são MEI', ['percentual de mei', 'proporcao de mei', 'parte de mei', 'mei em relacao as empresas'],
          _pct_mei, tipo='taxa', proximo='mei_servico', definicao='mei',
          modelo='Em {onde}, {valor} das empresas ativas são MEI.|{valor} das empresas ativas de {onde} são MEI.',
          pergunta='Que parte das empresas de {onde} é MEI?'),
        I('mei_servico', 'MEI em atividades típicas de serviço a empresas (estimativa)',
          ['mei de servico', 'mei servico a empresas', 'pejotizacao', 'pejotizados', 'mei prestando servico'],
          _campo_bairro('mei_servico', 'MEI', 'cnpj', soma_cidade=True), tipo='conta', definicao='meiServico',
          modelo='Em {onde}, {valor} MEI estão em atividades típicas de quem presta serviço contínuo a uma empresa. ' + MEI,
          pergunta='Quantos MEI de {onde} estão em atividades típicas de serviço a empresas?'),
        I('mei_negocio', 'MEI fora das atividades de serviço a empresas (estimativa)',
          ['mei negocio proprio', 'mei de negocio', 'mei com negocio proprio'],
          _campo_bairro('mei_negocio', 'MEI', 'cnpj', soma_cidade=True), tipo='conta', definicao='meiNegocio',
          modelo='Em {onde}, {valor} MEI estão fora das atividades típicas de serviço a empresas. ' + MEI,
          pergunta='Quantos MEI de {onde} estão fora das atividades de serviço a empresas?'),
        I('microempresas', 'Microempresas', ['microempresa', 'microempresas', 'micro empresas', 'me'],
          _porte('2', 'microempresas'), tipo='conta', definicao='portes',
          modelo='Em {onde}, há {valor} microempresas ativas.|{onde} tem {valor} microempresas ativas.',
          pergunta='Quantas microempresas há em {onde}?'),
        I('pequeno_porte', 'Empresas de pequeno porte', ['pequeno porte', 'pequenas empresas', 'epp', 'empresas pequenas'],
          _porte('3', 'empresas de pequeno porte'), tipo='conta', definicao='portes',
          modelo='Em {onde}, há {valor} empresas de pequeno porte ativas.', pergunta='Quantas empresas de pequeno porte há em {onde}?'),
        I('demais_portes', 'Empresas de médio e grande porte', ['medio porte', 'grande porte', 'grandes empresas', 'medias empresas',
                                                                 'empresas grandes', 'demais portes'],
          _porte('4', 'empresas'), tipo='conta', definicao='portes',
          modelo='Em {onde}, há {valor} empresas fora dos portes MEI, micro e pequeno (as médias e grandes).',
          pergunta='Quantas empresas médias e grandes há em {onde}?'),
        I('encerramentos', 'Encerramentos declarados', ['encerramentos', 'empresas fecharam', 'fecharam', 'empresas fechadas', 'fechamentos',
                                                        'baixas', 'empresas que fecharam', 'quantas fecharam', 'encerradas'],
          _serie_campo('saidas_encerramento', 'encerramentos'), aceita_ano=True, tipo='conta', definicao='encerramentos',
          modelo='Em {onde}, {valor} empresas pediram o encerramento em {ano}. Esse número conta só quem deu baixa por conta própria: '
                 'parte dos negócios fecha sem avisar a Receita, e as saídas feitas pela própria Receita ficam fora.|'
                 '{onde} teve {valor} encerramentos declarados em {ano}. Vale lembrar que nem todo negócio que fecha dá baixa no cadastro, '
                 'então o fechamento real pode ser maior.',
          pergunta='Quantas empresas encerraram em {onde} no último ano?'),
        I('saidas_adm', 'Saídas administrativas', ['saidas administrativas', 'baixa de oficio', 'baixas de oficio', 'inaptas', 'empresas inaptas'],
          _serie_campo('saidas_administrativas', 'saídas'), aceita_ano=True, tipo='conta', definicao='saidasAdm',
          modelo='Em {onde}, a Receita tirou {valor} empresas do cadastro em {ano} (baixas de ofício, inaptidões e suspensões), em geral empresas já paradas.',
          pergunta='Quantas saídas administrativas houve em {onde} no último ano?'),
        I('filiais', 'Empresas que são filiais', ['filiais', 'filial'], _campo_bairro('filiais', 'filiais', 'cnpj', soma_cidade=True),
          tipo='conta', pergunta='Quantas filiais há em {onde}?', modelo='Em {onde}, {valor} das empresas ativas são filiais.'),
        I('capital_mediano', 'Capital social mediano', ['capital social', 'capital mediano', 'capital das empresas'], _capital,
          tipo='taxa', exige_bairro=True, definicao='setorCapital', pergunta='Qual o capital social mediano das empresas de {onde}?',
          modelo='Em {onde}, metade das empresas declara capital social abaixo de {valor} e metade acima.'),
        I('saldo_empregos', 'Saldo de empregos em 12 meses',
          ['saldo de empregos', 'saldo', 'saldo do caged', 'empregos criados', 'vagas criadas', 'geracao de empregos', 'criou empregos',
           'gerou empregos', 'admissoes menos desligamentos', 'empregos gerados'],
          _caged_12m('saldo'), so_cidade=True, aceita_setor=True, ranking=False, tipo='', definicao='saldo12', proximo='admissoes',
          modelo='Nos últimos 12 meses ({ano}), o saldo de empregos com carteira em {onde_setor} foi de {valor_sinal}.',
          pergunta='Qual o saldo de empregos em Porto Alegre nos últimos 12 meses?'),
        I('saldo_mes', 'Saldo de empregos no último mês', ['saldo do mes', 'saldo do ultimo mes', 'saldo mensal', 'ultimo mes do caged'],
          _saldo_mes, so_cidade=True, ranking=False, definicao='saldoMes',
          modelo='Em {ano}, o saldo de empregos com carteira em Porto Alegre foi de {valor_sinal}.',
          pergunta='Qual o saldo de empregos do último mês em Porto Alegre?'),
        I('admissoes', 'Admissões em 12 meses', ['admissoes', 'contratacoes', 'contratados', 'pessoas contratadas', 'quantos foram contratados',
                                                 'contratos'],
          _caged_12m('admissoes'), so_cidade=True, aceita_setor=True, ranking=False, definicao='admDeslig', proximo='desligamentos',
          modelo='Nos últimos 12 meses ({ano}), foram {valor} admissões com carteira em {onde_setor}.',
          pergunta='Quantas admissões com carteira houve em Porto Alegre em 12 meses?'),
        I('desligamentos', 'Desligamentos em 12 meses', ['desligamentos', 'demissoes', 'demitidos', 'pessoas demitidas', 'quantos foram demitidos'],
          _caged_12m('desligamentos'), so_cidade=True, aceita_setor=True, ranking=False, definicao='admDeslig', proximo='saldo_empregos',
          modelo='Nos últimos 12 meses ({ano}), foram {valor} desligamentos de empregos com carteira em {onde_setor}.',
          pergunta='Quantos desligamentos houve em Porto Alegre em 12 meses?'),
        I('salario_admissao', 'Salário mediano de admissão',
          ['salario de admissao', 'salario de entrada', 'salario inicial', 'quanto ganha quem e contratado', 'salario dos contratados',
           'salario de contratacao'],
          _salario_admissao, so_cidade=True, aceita_setor=True, ranking=False, tipo='', definicao='salarioAdmissao',
          modelo='Quem foi contratado com carteira em {onde_setor} nos últimos 12 meses ({ano}) começou ganhando, na mediana, {valor}.',
          pergunta='Qual o salário de entrada em Porto Alegre?'),
        I('remuneracao_mediana', 'Remuneração mediana', ['salario mediano', 'remuneracao mediana', 'mediana dos salarios', 'mediana salarial'],
          _rem_cidade('p50'), so_cidade=True, ranking=False, definicao='remMediana',
          modelo='Em Porto Alegre, metade dos empregos formais paga menos de {valor} por mês e metade paga mais ({ano}).',
          pergunta='Qual a remuneração mediana em Porto Alegre?'),
        I('gini', 'Desigualdade dos salários (Gini)', ['gini', 'indice de gini', 'desigualdade', 'desigualdade salarial', 'desigualdade dos salarios'],
          _rem_cidade('gini', ''), so_cidade=True, ranking=False, definicao='gini',
          modelo='O índice de Gini dos salários formais de Porto Alegre é {valor} ({ano}), numa escala de 0 (todos iguais) a 1 (máxima desigualdade).',
          pergunta='Qual a desigualdade dos salários em Porto Alegre?'),
        I('empregadores', 'Empregadores', ['empregadores', 'empresas que empregam', 'empresas com empregados', 'estabelecimentos empregadores'],
          _empregadores, tipo='conta', definicao='empregadores',
          modelo='Em {onde}, {valor} estabelecimentos tinham pelo menos um empregado com carteira ({ano}).',
          pergunta='Quantos empregadores há em {onde}?'),
        I('pct_publico', 'Empregos na administração pública', ['servidores', 'servidores publicos', 'emprego publico', 'empregos publicos',
                                                                'setor publico', 'funcionalismo'],
          _pct_publico, so_cidade=True, ranking=False, definicao='vinculosPublicos',
          modelo='Em Porto Alegre, {valor} dos empregos formais estão na administração pública ({ano}).',
          pergunta='Que parte dos empregos de Porto Alegre é pública?'),
        I('empregos_morador', 'Empregos formais por 100 moradores', ['empregos por morador', 'empregos por 100 moradores', 'polo de trabalho',
                                                                      'bairro dormitorio', 'movimento de pessoas', 'fluxo de pessoas',
                                                                      'gente de fora', 'movimentado'],
          _empregos_por_morador, tipo='taxa', definicao='empregosMorador',
          modelo='Em {onde}, há {valor} empregos formais para cada 100 moradores ({ano}).',
          pergunta='Quantos empregos há para cada 100 moradores em {onde}?'),
        I('idosos', 'Moradores com 60 anos ou mais', ['idosos', 'terceira idade', '60 anos ou mais', 'mais de 60 anos', 'populacao idosa'],
          _faixa_idade(3), tipo='taxa', definicao='idosos',
          modelo='Em {onde}, {valor} dos moradores têm 60 anos ou mais ({ano}).', pergunta='Que parte dos moradores de {onde} tem 60 anos ou mais?'),
        I('jovens', 'Moradores de 15 a 29 anos', ['jovens', 'populacao jovem', '15 a 29 anos', 'juventude'],
          _faixa_idade(1), tipo='taxa', definicao='bairroIdade',
          modelo='Em {onde}, {valor} dos moradores têm de 15 a 29 anos ({ano}).', pergunta='Que parte dos moradores de {onde} tem de 15 a 29 anos?'),
        I('criancas', 'Moradores de 0 a 14 anos', ['criancas', '0 a 14 anos', 'menores de 15'],
          _faixa_idade(0), tipo='taxa', definicao='bairroIdade',
          modelo='Em {onde}, {valor} dos moradores têm até 14 anos ({ano}).', pergunta='Que parte dos moradores de {onde} tem até 14 anos?'),
        I('enderecos_comercio', 'Endereços de comércio e serviços', ['enderecos comerciais', 'enderecos de comercio', 'pontos comerciais',
                                                                       'estabelecimentos comerciais', 'lojas de rua'],
          _enderecos('comercio', 'endereços'), tipo='conta', definicao='enderecosComercio',
          modelo='O Censo registrou {valor} endereços de comércio e serviços em {onde}.',
          pergunta='Quantos endereços de comércio e serviços há em {onde}?'),
    ]


def indicadores():
    I = Indicador
    lista = [
        I('empresas_setor', 'Empresas ativas do setor', ['empresas do setor', 'empresas de setor'], _empresas_setor,
          exige_setor=True, ranking=False, tipo='conta', proximo='empregos_setor',
          modelo='Em {onde}, há {valor} empresas ativas no setor de {setor}. A conta inclui MEI, e parte deles presta serviço a outra empresa.'
                 '|{onde} tem {valor} empresas ativas em {setor}, contando também os MEI (parte deles presta serviço a outra empresa).',
          pergunta='Quantas empresas de {setor} há em {onde}?'),
        I('empregos_setor', 'Empregos formais do setor', ['empregos do setor', 'vinculos do setor'], _empregos_setor,
          exige_setor=True, ranking=False, tipo='conta', proximo='salario_setor',
          modelo='Em {onde}, o setor de {setor} tem {valor} empregos formais ({ano}).|{setor_cap} soma {valor} empregos formais em {onde} ({ano}).',
          pergunta='Quantos empregos formais em {setor} há em {onde}?',
          nota_bairro='Por bairro, o emprego é contado no endereço de quem emprega.'),
        I('salario_setor', 'Remuneração média do setor', ['salario do setor', 'remuneracao do setor'], _salario_setor,
          exige_setor=True, so_cidade=True, ranking=False, tipo='taxa', proximo='empregos_setor',
          modelo='Em Porto Alegre, quem tem carteira assinada em {setor} ganha, em média, {valor} ({ano}).',
          pergunta='Quanto ganha, em média, quem trabalha em {setor} em Porto Alegre?'),
        I('ocupacoes', 'Ocupações que mais contrataram',
          ['profissao', 'profissoes', 'ocupacao', 'ocupacoes', 'cargo', 'cargos', 'funcao', 'funcoes', 'profissoes mais contratadas',
           'profissoes que mais contratam', 'ocupacoes que mais contratam', 'cargos que mais contratam', 'profissoes com mais vagas',
           'profissoes que mais empregam', 'principais profissoes', 'profissoes mais comuns', 'cargos mais comuns',
           'o que mais contrata', 'quais profissoes mais contratam', 'quais ocupacoes mais contratam'],
          _ocupacoes, so_cidade=True, ranking=False, pergunta='Quais profissões mais contrataram em Porto Alegre?',
          pistas=['contratando', 'contratacao', 'contratacoes', 'admissoes', 'contrata']),
        I('empresas_ativas', 'Empresas ativas',
          ['empresas', 'quantas empresas', 'numero de empresas', 'total de empresas', 'negocios', 'quantos negocios',
           'empresas existentes', 'empresas funcionando', 'empresas registradas', 'cnpjs ativos', 'estabelecimentos'],
          _empresas_ativas, aceita_ano=True,
          modelo='Em {onde}, há {valor} empresas ativas{periodo}.|{onde} conta com {valor} empresas ativas{periodo}.', proximo='aberturas', tipo='conta',
          pergunta='Quantas empresas ativas há em {onde}?', pistas=['firma', 'firmas', 'cnpj', 'cnpjs', 'empreendimentos', 'empreendedores']),
        I('aberturas', 'Aberturas de empresas em 12 meses',
          ['aberturas', 'abertura', 'empresas abertas', 'novas empresas', 'empresas novas', 'aberturas em 12 meses',
           'abriram', 'empresas abriram', 'novos negocios', 'negocios abertos', 'empresas criadas', 'empresas abertas no ano'],
          _aberturas, aceita_ano=True,
          modelo='Em {onde}, foram abertas {valor} empresas{recorte}.|{onde} registrou {valor} aberturas de empresas{recorte}.', proximo='empresas_ativas', tipo='conta',
          pergunta='Quantas empresas abriram em {onde} nos últimos 12 meses?', pistas=['crescendo', 'crescimento', 'abrindo', 'surgindo']),
        I('empresas_por_mil', 'Empresas por mil moradores',
          ['densidade empresarial', 'empresas por habitante', 'empresas por mil habitantes', 'densidade de empresas'],
          _por_mil,
          modelo='Em {onde}, são cerca de {valor} empresas para cada mil moradores.|A densidade empresarial de {onde} é de cerca de {valor} empresas por mil moradores.', proximo='empresas_ativas', tipo='taxa',
          pergunta='Quantas empresas há por mil moradores em {onde}?', pistas=['densidade', 'proporcao']),
        I('idade_empresas', 'Idade média das empresas',
          ['idade das empresas', 'idade media', 'empresas antigas', 'tempo de existencia das empresas', 'ha quanto tempo existem'],
          _campo_bairro('idade_media_empresas', 'anos', 'cnpj', chave_cidade=('mapa', 'idade_media_empresas_cidade')),
          modelo='As empresas de {onde} têm, em média, {valor} anos de existência.|A idade média das empresas de {onde} é de {valor} anos.', proximo='aberturas', tipo='taxa',
          pergunta='Qual a idade média das empresas em {onde}?', pistas=['antigas', 'tradicionais', 'velhas', 'longevidade']),
        I('populacao', 'População',
          ['habitantes', 'moradores', 'quantas pessoas', 'moram', 'quantas pessoas moram', 'pessoas moram', 'residentes',
           'tamanho da populacao', 'quantos habitantes', 'numero de habitantes'],
          _campo_bairro('populacao', 'habitantes', 'censo', chave_cidade=('mapa', 'populacao')),
          modelo='{onde} tem {valor} habitantes ({ano}).|Segundo o Censo ({ano}), {onde} tem {valor} habitantes.', proximo='renda_media', tipo='conta',
          pergunta='Quantas pessoas moram em {onde}?', pistas=['gente', 'povo', 'populoso', 'populosos', 'pessoas', 'cheio']),
        I('domicilios', 'Domicílios',
          ['casas', 'residencias', 'moradias', 'domicilio', 'quantas casas', 'quantos domicilios', 'numero de domicilios'],
          _campo_bairro('domicilios', 'domicílios', 'censo', soma_cidade=True),
          modelo='Em {onde}, são {valor} domicílios ({ano}).|{onde} reúne {valor} domicílios ({ano}).', proximo='renda_media', tipo='conta',
          pergunta='Quantos domicílios há em {onde}?', pistas=['apartamentos', 'familias', 'lares']),
        I('renda_media', 'Renda média do responsável pelo domicílio',
          ['renda media', 'renda', 'rendimento', 'rendimento medio', 'renda do responsavel', 'renda das familias', 'renda familiar'],
          _campo_bairro('renda_media', 'R$', 'censo', chave_cidade=('mapa', 'renda_media_cidade')),
          modelo='Em {onde}, o responsável pelo domicílio ganha, em média, {valor} ({ano}).|A renda média do responsável pelo domicílio em {onde} é de {valor} ({ano}).', proximo='remuneracao', tipo='taxa',
          pergunta='Qual a renda média do responsável pelo domicílio em {onde}?',
          pistas=['rico', 'ricos', 'pobre', 'pobres', 'poder aquisitivo', 'classe', 'nobre', 'nobres', 'dinheiro', 'poder de compra']),
        I('pct_20a59', 'População de 20 a 59 anos',
          ['20 a 59 anos', 'populacao em idade ativa', 'idade ativa', 'adultos', 'pessoas em idade de trabalhar'],
          _campo_bairro('pct_20a59', '%', 'censo', chave_cidade=('mapa', 'pct_20a59_cidade')),
          modelo='Em {onde}, {valor} das pessoas têm entre 20 e 59 anos ({ano}).|{valor} da população de {onde} está na faixa de 20 a 59 anos ({ano}).', proximo='populacao', tipo='taxa',
          pergunta='Quantos moradores de {onde} têm de 20 a 59 anos?', pistas=['jovens', 'idosos', 'idade', 'faixa etaria', 'envelhecido']),
        I('vinculos', 'Empregos formais',
          ['vinculos', 'vinculos de emprego', 'empregos', 'emprego', 'vagas', 'postos de trabalho', 'trabalhadores',
           'carteira assinada', 'quantos empregos', 'pessoas empregadas', 'mercado de trabalho'],
          _vinculos,
          modelo='Em {onde}, há {valor} empregos formais ({ano}).|{onde} concentra {valor} empregos formais ({ano}).', proximo='remuneracao', tipo='conta',
          pergunta='Quantos empregos formais há em {onde}?', pistas=['trabalho', 'trabalha', 'trabalham', 'emprega', 'empregados', 'funcionarios', 'desemprego'],
          nota_bairro='Por bairro, o emprego é contado no endereço de quem emprega, e o setor público pesa muito em bairros com órgãos de governo, como o Centro Histórico.'),
        I('remuneracao', 'Remuneração média dos vínculos',
          ['salario', 'salarios', 'salario medio', 'remuneracao media', 'remuneracao', 'ganho medio', 'ganham', 'pagam',
           'ganha', 'ganho', 'ganhos', 'quanto ganha', 'quanto ganha um trabalhador', 'quanto ganha quem trabalha', 'quem trabalha', 'quem tem carteira', 'carteira assinada', 'com carteira', 'quanto ganham as pessoas',
           'quanto as pessoas ganham', 'quanto pagam'],
          _remuneracao,
          modelo='Quem tem carteira assinada em {onde} ganha, em média, {valor} ({ano}).|A remuneração média dos empregos formais em {onde} é de {valor} ({ano}).', proximo='vinculos', tipo='taxa',
          pergunta='Quanto ganha, em média, quem tem carteira assinada em {onde}?', pistas=['paga', 'pagamento', 'remunera', 'ordenado', 'contracheque'],
          nota_bairro='No bairro, esse valor é uma estimativa feita a partir das atividades que existem ali, não a média medida dos salários.'),
    ]
    # Definições dos botões "i" das telas (static/info.js) que a Rê usa para explicar cada indicador.
    definicoes = {'empresas_setor': 'secoes', 'empregos_setor': 'vinculosSetor', 'salario_setor': 'remSetor', 'ocupacoes': 'ocupacoes',
                  'empresas_ativas': 'empresas', 'aberturas': 'aberturas', 'empresas_por_mil': 'empresasMil', 'idade_empresas': 'idadeMedia',
                  'populacao': 'pop', 'domicilios': 'dom', 'renda_media': 'renda', 'pct_20a59': 'bairroIdade', 'vinculos': 'vinculos',
                  'remuneracao': 'remMediaCidade'}
    lista += indicadores_extras()
    for ind in lista:
        ind.definicao = definicoes.get(ind.id, ind.definicao)
        if ind.id == 'remuneracao':
            ind.definicao_bairro = 'remMedia'
    return lista


def _definicoes():
    from django.contrib.staticfiles import finders
    caminho = finders.find('info.js')
    defs = carregar_definicoes(caminho) if caminho else {}
    if not defs:
        log.warning('definições de static/info.js não lidas; a Rê não vai explicar indicadores')
    return defs


def _com_cache(ind):
    original = ind.consulta

    def consulta(p):
        chave = 'assistente:' + hashlib.md5(f'{_versao()}|{ind.id}|{p.bairro}|{p.ano}|{p.mes}|{p.setor}'.encode()).hexdigest()   # sem acento nem espaço
        achado = cache.get(chave)
        if achado is not None:
            return achado[0]
        dado = original(p)
        cache.set(chave, (dado,), 3600)    # a tupla permite guardar "sem informação" (None)
        return dado
    ind.consulta = consulta
    return ind


# --------------------------------------------------------------------------- instância

_lock = threading.Lock()
_atual = {'versao': None, 'roteador': None}


def _construir(com_claude=True):
    claude = None
    if com_claude and os.environ.get('ANTHROPIC_API_KEY'):
        claude = ClaudeAPI(os.environ.get('INVESTPOA_MODELO_CLAUDE', 'claude-sonnet-5-5'))
    url = os.environ.get('INVESTPOA_MODELO_ABERTO_URL')
    aberto = ModeloAbertoHTTP(url=url, modelo=os.environ.get('INVESTPOA_MODELO_ABERTO', 'qwen2.5:7b'),
                              api_key=os.environ.get('INVESTPOA_MODELO_ABERTO_KEY')) if url else None
    return Roteador([_com_cache(i) for i in indicadores()],
                    list(m.Bairro.objects.values_list('nome', flat=True)),
                    aberto, claude, CotaBanco(), registrar_uso,
                    setores=dict(m.Secao.objects.values_list('letra', 'nome')) or None, definicoes=_definicoes(),
                    ocupacoes=dados_ocupacoes)


def obter_roteador():
    """Reconstrói quando os dados são recarregados (a lista de bairros vem do banco)."""
    versao = _versao()
    with _lock:
        if _atual['versao'] != versao or _atual['roteador'] is None:
            try:
                _atual['roteador'] = _construir()
            except ImportError:
                log.error('pacote anthropic não instalado; camada 3 desligada')
                _atual['roteador'] = _construir(com_claude=False)
            _atual['versao'] = versao
        return _atual['roteador']
