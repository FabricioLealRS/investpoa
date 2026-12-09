"""Classificações usadas para ler o cadastro de CNPJ como economia, e não só como cadastro.

Tudo aqui é convenção publicada na página de Metodologia (`/metodologia`): quem lê os números precisa saber o que entrou em cada grupo.

1. Natureza jurídica: só "empresa" (entidades empresariais, natureza 2xx) entra nos indicadores de empresas. Condomínios, associações, igrejas,
   sindicatos e fundações (3xx), órgãos públicos (1xx) e demais naturezas são "outros cadastros" e aparecem à parte.
   Holdings e sociedades de participação (CNAE 6462-0/00 e 6463-8/00) também ficam fora: não são atividade econômica no bairro.
2. MEI de prestação de serviço a empresas: MEI em atividades típicas de quem presta serviço continuado a um contratante (vendedor, apoio
   administrativo, treinamento, TI, consultoria) ou trabalha por plataforma (motorista, entregador). Muitas vezes é trabalho, não um negócio
   com clientes próprios ("pejotização"). A lista é uma convenção revisável, não uma prova sobre cada CNPJ.
3. Motivo da saída do cadastro: encerramento declarado (a empresa pediu a baixa ou encerrou falência/liquidação), reorganização
   (incorporação, fusão, cisão) e saída administrativa (baixa de ofício, inaptidão, suspensão, nulidade), que a Receita faz em lote e que
   costuma acontecer anos depois de o negócio parar.
"""

ATIVA = '02'
SITUACOES = {'01': 'Nula', '02': 'Ativa', '03': 'Suspensa', '04': 'Inapta', '08': 'Baixada'}

# ------------------------------------------------------------------ natureza jurídica

CATEGORIAS = {'empresa': 'Empresas', 'entidade': 'Condomínios, associações e outras entidades sem fins lucrativos',
              'publico': 'Administração pública', 'outro': 'Outras naturezas jurídicas'}
CNAES_HOLDING = {'6462000', '6463800'}
CNAE_CONDOMINIO = '8112500'


def categoria(natureza, cnae=''):
    """'empresa', 'entidade', 'publico' ou 'outro'. Sem natureza (cadastro incompleto) conta como empresa, salvo condomínio."""
    n = (natureza or '').strip()
    if cnae == CNAE_CONDOMINIO:
        return 'entidade'
    if not n:
        return 'empresa' if cnae not in CNAES_HOLDING else 'outro'
    if n[0] == '2':
        return 'outro' if cnae in CNAES_HOLDING else 'empresa'
    if n[0] == '3':
        return 'entidade'
    if n[0] == '1':
        return 'publico'
    return 'outro'


# ------------------------------------------------------------------ MEI de prestação de serviço a empresas

MEI_SERVICO_EMPRESAS = {
    '7319002': 'Promoção de vendas',
    '7319003': 'Marketing direto',
    '7319004': 'Consultoria em publicidade',
    '7490104': 'Intermediação e agenciamento de serviços e negócios',
    '7020400': 'Consultoria em gestão empresarial',
    '8211300': 'Serviços combinados de escritório e apoio administrativo',
    '8219999': 'Preparação de documentos e apoio administrativo',
    '8220200': 'Teleatendimento',
    '8291100': 'Cobrança e informações cadastrais',
    '8299799': 'Outros serviços prestados principalmente às empresas',
    '8599604': 'Treinamento em desenvolvimento profissional e gerencial',
    '8599699': 'Outras atividades de ensino',
    '6201501': 'Desenvolvimento de programas sob encomenda',
    '6202300': 'Desenvolvimento e licenciamento de programas customizáveis',
    '6203100': 'Desenvolvimento e licenciamento de programas não customizáveis',
    '6204000': 'Consultoria em tecnologia da informação',
    '6209100': 'Suporte técnico e manutenção em informática',
    '6311900': 'Tratamento de dados e hospedagem',
    '7410202': 'Design de interiores',
    '7410299': 'Atividades de design',
    '7810800': 'Seleção e agenciamento de mão de obra',
    '7830200': 'Fornecimento e gestão de recursos humanos para terceiros',
    '8230001': 'Organização de feiras, congressos e eventos',
    '8712300': 'Apoio e assistência a idosos e pessoas com deficiência (cuidadores)',
    '4923001': 'Táxi',
    '4923002': 'Transporte de passageiros: locação de automóveis com motorista (aplicativo)',
    '5320201': 'Malote',
    '5320202': 'Entrega rápida (aplicativo)',
    '4930201': 'Transporte rodoviário de carga municipal',
}


def tipo_negocio(cnae, mei):
    """Tipologia das empresas: 'mei_servico' (MEI de prestação de serviço a empresas), 'mei_negocio' (demais MEI) ou 'empresa' (fora do MEI)."""
    if not mei:
        return 'empresa'
    return 'mei_servico' if cnae in MEI_SERVICO_EMPRESAS else 'mei_negocio'


# ------------------------------------------------------------------ motivo da saída

# Códigos conferidos na tabela de motivos da Receita (Motivos.zip, edição 2026-11). Quando a carga traz essa tabela, a descrição de cada
# motivo decide (palavras abaixo); os conjuntos de códigos só valem quando a descrição não está disponível.
# Encerramento: a própria empresa pediu a baixa (em análise ou já deferida, inclusive a baixa simplificada de ME/EPP da LC 123/2006, a baixa deferida pela Receita
# que aguarda o convênio estadual/municipal e a baixa já registrada na Junta), encerrou falência ou liquidação, não iniciou atividade ou o MEI faleceu.
MOTIVOS_ENCERRAMENTO = {'01', '05', '06', '09', '10', '17', '37', '38', '39', '42', '43', '44', '45', '46', '47', '54', '55', '75', '80'}
# Reorganização: o negócio continua em outro CNPJ ou estabelecimento (incorporação, fusão, cisão, transpasse, filial que vira matriz ou é unificada).
MOTIVOS_REORGANIZACAO = {'02', '03', '04', '07', '08', '28', '31', '33'}
PALAVRAS_ENCERRAMENTO = ('LIQUIDACAO VOLUNTARIA', 'FALENCIA', 'ENCERRAMENTO DA LIQUIDACAO', 'LIQUIDACAO JUDICIAL', 'NAO INICIO DE ATIVIDADE',
                         'EXTINCAO POR ENCERRAMENTO', 'OBITO', 'TRATAMENTO DIFERENCIADO DADO AS ME E EPP', 'BAIXA DEFERIDA PELA RFB',
                         'BAIXA DE PRODUTOR RURAL', 'BAIXA REGISTRADA NA JUNTA', 'BAIXA INICIADA', 'DEFERIDO PELO CONVENENTE')
PALAVRAS_REORGANIZACAO = ('INCORPORACAO', 'FUSAO', 'CISAO', 'TRANSPASSE', 'TRANSFORMACAO', 'ELEVACAO A MATRIZ', 'TRANSFERENCIA FILIAL',
                          'UNIFICACAO DA FILIAL', 'TRANSFERENCIA DO ORGAO')
TIPOS_SAIDA = {'encerramento': 'Encerramento declarado', 'administrativa': 'Saída administrativa (de ofício, inapta, suspensa)',
               'reorganizacao': 'Reorganização (incorporação, fusão, cisão)'}


def _sem_acento(t):
    import unicodedata
    return unicodedata.normalize('NFKD', t or '').encode('ascii', 'ignore').decode().upper()


def tipo_saida(situacao, motivo, descricoes=None):
    """'encerramento', 'reorganizacao' ou 'administrativa'. `descricoes` = {código do motivo: descrição} da edição carregada."""
    m = (motivo or '').strip().zfill(2)
    if situacao != '08':
        return 'administrativa'
    d = _sem_acento((descricoes or {}).get(m, ''))
    if d:
        if any(p in d for p in PALAVRAS_REORGANIZACAO):
            return 'reorganizacao'
        if any(p in d for p in PALAVRAS_ENCERRAMENTO):
            return 'encerramento'
        return 'administrativa'
    if m in MOTIVOS_ENCERRAMENTO:
        return 'encerramento'
    if m in MOTIVOS_REORGANIZACAO:
        return 'reorganizacao'
    return 'administrativa'


def metodologia():
    """Listas que a página de Metodologia mostra."""
    return {
        'categorias': CATEGORIAS,
        'mei_servico': sorted(MEI_SERVICO_EMPRESAS.items()),
        'holdings': sorted(CNAES_HOLDING),
        'tipos_saida': TIPOS_SAIDA,
        'palavras_encerramento': PALAVRAS_ENCERRAMENTO,
        'palavras_reorganizacao': PALAVRAS_REORGANIZACAO,
    }
