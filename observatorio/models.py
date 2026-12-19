"""Modelos do InvestPOA.

Regras (ver CLAUDE.md): só Porto Alegre; só dados agregados (nunca CNPJ, nome, endereço ou posição de empresa);
dado ausente é NULL ("sem informação"), nunca zero.
"""
from uuid import uuid4

from django.contrib.gis.db import models as gis
from django.db import models


class EdicaoDados(models.Model):
    """De onde veio cada conjunto de dados e a que data ele se refere (mostrado como "dados de…" nas páginas)."""
    FONTES = [
        ('cnpj', 'Cadastro CNPJ (Receita Federal)'),
        ('malha', 'Malha de bairros'),
        ('censo', 'Censo 2022 (IBGE)'),
        ('rais', 'RAIS (MTE)'),
        ('caged', 'CAGED (MTE)'),
        ('iss', 'ISS (Receita Municipal)'),
    ]
    fonte = models.CharField(max_length=10, choices=FONTES, unique=True)
    referencia = models.CharField('referência', max_length=40, help_text='Competência ou ano a que os dados se referem.')
    descricao = models.CharField('descrição', max_length=200, blank=True)
    gerada_em = models.DateField('gerada em', null=True, blank=True)
    carregada_em = models.DateTimeField('carregada em', auto_now=True)

    class Meta:
        verbose_name = 'edição de dados'
        verbose_name_plural = 'edições de dados'
        ordering = ['fonte']

    def __str__(self):
        return f'{self.get_fonte_display()}: {self.referencia}'


class ResumoCidade(models.Model):
    """Blocos de totais da cidade que não têm tabela própria (resumo do mapa, máscara, metadados do panorama…)."""
    chave = models.CharField(max_length=30, unique=True)
    dados = models.JSONField()

    class Meta:
        verbose_name = 'resumo da cidade'
        verbose_name_plural = 'resumos da cidade'

    def __str__(self):
        return self.chave


class Secao(models.Model):
    """Seção da CNAE 2.0 (A a U), mais '?' para atividade não classificada."""
    letra = models.CharField(max_length=1, primary_key=True)
    nome = models.CharField(max_length=120)
    ordem = models.PositiveSmallIntegerField()

    class Meta:
        verbose_name = 'seção da CNAE'
        verbose_name_plural = 'seções da CNAE'
        ordering = ['ordem']

    def __str__(self):
        return f'{self.letra}: {self.nome}'


class Atividade(models.Model):
    """Subclasse da CNAE (7 dígitos). Mesma atividade = mesma subclasse; parecidas = mesmo grupo (3 primeiros dígitos)."""
    codigo = models.CharField(max_length=7, unique=True)
    descricao = models.CharField('descrição', max_length=300)

    class Meta:
        verbose_name = 'atividade (CNAE)'
        verbose_name_plural = 'atividades (CNAE)'
        ordering = ['codigo']

    @property
    def grupo(self):
        return self.codigo[:3]

    def __str__(self):
        return f'{self.codigo} {self.descricao}'


class Bairro(models.Model):
    codigo = models.CharField(max_length=10, unique=True, help_text='Código IBGE do bairro (10 dígitos).')
    nome = models.CharField(max_length=120)
    area_km2 = models.FloatField('área (km²)')
    geometria = models.JSONField(help_text='Geometria simplificada (GeoJSON).')
    geom = gis.MultiPolygonField('geometria completa', srid=4326, null=True, blank=True,
                                 help_text='Malha oficial do IBGE recortada ao limite; usada para achar o bairro de um ponto.')
    # Censo 2022: soma dos setores censitários pelo código de bairro do IBGE (rateio por área só para setor sem bairro).
    populacao = models.PositiveIntegerField('população', null=True, blank=True)
    domicilios = models.PositiveIntegerField('domicílios', null=True, blank=True)
    renda_media = models.PositiveIntegerField('renda média do responsável (R$)', null=True, blank=True)
    pct_20a59 = models.FloatField('% de 20 a 59 anos', null=True, blank=True)
    # Cadastro CNPJ, edição mais recente (mapa). "Empresas" = natureza jurídica empresarial, sem holdings (ver extracao/classificacao.py).
    ativas = models.PositiveIntegerField('empresas ativas', null=True, blank=True)
    mei_negocio = models.PositiveIntegerField('MEI de negócio próprio ativos', null=True, blank=True)
    mei_servico = models.PositiveIntegerField('MEI de prestação de serviço a empresas ativos', null=True, blank=True)
    outros_cadastros = models.PositiveIntegerField('outros CNPJs ativos (condomínios, entidades, órgãos)', null=True, blank=True)
    filiais = models.PositiveIntegerField('empresas ativas que são filiais', null=True, blank=True)
    aberturas_12m = models.PositiveIntegerField('aberturas em 12 meses', null=True, blank=True)
    idade_media_empresas = models.FloatField('idade média das empresas (anos)', null=True, blank=True)
    portes = models.JSONField(default=dict, blank=True, help_text='Código do porte → empresas ativas.')
    secoes = models.JSONField(default=dict, blank=True, help_text='Seção da CNAE → empresas ativas.')
    atividades_top = models.JSONField(default=list, blank=True, help_text='[[cnae, empresas], …] das 5 mais comuns.')
    # Panorama das empresas (edição mais recente).
    pan_idade = models.JSONField('panorama: faixas de idade', default=list, blank=True)
    pan_portes = models.JSONField('panorama: portes', default=list, blank=True)
    pan_secoes = models.JSONField('panorama: seções', default=dict, blank=True)
    pan_idade_media = models.FloatField('panorama: idade média (anos)', null=True, blank=True)
    capital_mediano = models.BigIntegerField('capital social mediano (R$)', null=True, blank=True)
    capital_ajustado = models.BigIntegerField('capital social médio, sem extremos (R$)', null=True, blank=True)

    class Meta:
        ordering = ['nome']

    def __str__(self):
        return self.nome


class EmpresasBairroAtividade(models.Model):
    """Empresas ativas por bairro e atividade (CNAE principal), na edição mais recente do cadastro."""
    bairro = models.ForeignKey(Bairro, on_delete=models.CASCADE, related_name='por_atividade')
    atividade = models.ForeignKey(Atividade, on_delete=models.PROTECT, related_name='por_bairro')
    ativas = models.PositiveIntegerField()

    class Meta:
        verbose_name = 'empresas por bairro e atividade'
        verbose_name_plural = 'empresas por bairro e atividade'
        constraints = [models.UniqueConstraint(fields=['bairro', 'atividade'], name='uniq_bairro_atividade')]
        indexes = [models.Index(fields=['atividade'])]


class SerieEmpresasAno(models.Model):
    """Série anual por bairro (panorama): estoque no fim do ano, aberturas, saídas, MEI e Simples."""
    bairro = models.ForeignKey(Bairro, on_delete=models.CASCADE, related_name='serie')
    ano = models.PositiveSmallIntegerField()
    ativas = models.PositiveIntegerField('empresas ativas no fim do ano')
    aberturas = models.PositiveIntegerField()
    saidas = models.PositiveIntegerField('saídas')
    mei = models.PositiveIntegerField('MEI ativos')
    mei_aberturas = models.PositiveIntegerField('aberturas de MEI')
    mei_saidas = models.PositiveIntegerField('saídas de MEI')
    simples = models.PositiveIntegerField('optantes pelo Simples (fora o MEI)')
    mei_servico = models.PositiveIntegerField('MEI de prestação de serviço a empresas ativos', null=True, blank=True)
    mei_desenquadradas = models.PositiveIntegerField('saíram do MEI e seguiram ativas', null=True, blank=True)
    saidas_encerramento = models.PositiveIntegerField('saídas por encerramento declarado', null=True, blank=True)
    saidas_administrativas = models.PositiveIntegerField('saídas administrativas (de ofício, inapta, suspensa)', null=True, blank=True)
    saidas_reorganizacao = models.PositiveIntegerField('saídas por reorganização', null=True, blank=True)
    outros_cadastros = models.PositiveIntegerField('outros CNPJs ativos no fim do ano', null=True, blank=True)

    class Meta:
        verbose_name = 'série de empresas por ano'
        verbose_name_plural = 'séries de empresas por ano'
        ordering = ['bairro', 'ano']
        constraints = [models.UniqueConstraint(fields=['bairro', 'ano'], name='uniq_serie_bairro_ano')]


class EmpregoBairro(models.Model):
    """Vínculos da RAIS por bairro, estimados pelo CEP do estabelecimento. NULL = sem informação."""
    bairro = models.ForeignKey(Bairro, on_delete=models.CASCADE, related_name='emprego')
    ano = models.PositiveSmallIntegerField()
    vinculos = models.PositiveIntegerField('vínculos ativos', null=True, blank=True)
    estabelecimentos = models.PositiveIntegerField(null=True, blank=True)
    remuneracao_media = models.PositiveIntegerField('remuneração esperada pela composição de atividades (R$)', null=True, blank=True)
    vinculos_privados = models.PositiveIntegerField('vínculos fora da administração pública', null=True, blank=True)
    secoes = models.JSONField('vínculos por seção da CNAE', default=dict, blank=True)

    class Meta:
        verbose_name = 'emprego por bairro'
        verbose_name_plural = 'emprego por bairro'
        constraints = [models.UniqueConstraint(fields=['bairro', 'ano'], name='uniq_emprego_bairro_ano')]


class DistribuicaoCidade(models.Model):
    """Distribuições da cidade em linhas rótulo → valor (sexo, idade, escolaridade, faixas de renda…)."""
    TIPOS = [
        ('sexo', 'Vínculos por sexo'),
        ('faixa_etaria', 'Vínculos por faixa etária'),
        ('escolaridade', 'Vínculos por escolaridade'),
        ('tempo_emprego', 'Vínculos por tempo de emprego'),
        ('faixas_sm', 'Vínculos por faixa de remuneração (salários mínimos)'),
        ('rem_sexo', 'Remuneração por sexo (média e mediana)'),
        ('rem_tempo', 'Remuneração média por tempo de emprego'),
    ]
    tipo = models.CharField(max_length=20, choices=TIPOS)
    ordem = models.PositiveSmallIntegerField()
    rotulo = models.CharField('rótulo', max_length=80)
    valor = models.PositiveIntegerField()
    valor2 = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = 'distribuição da cidade'
        verbose_name_plural = 'distribuições da cidade'
        ordering = ['tipo', 'ordem']
        constraints = [models.UniqueConstraint(fields=['tipo', 'ordem'], name='uniq_distribuicao_ordem')]


class SetorEmprego(models.Model):
    """Emprego por seção da CNAE: vínculos e remuneração (RAIS) e admissões/desligamentos dos últimos 12 meses (CAGED)."""
    secao = models.OneToOneField(Secao, on_delete=models.CASCADE, related_name='emprego')
    vinculos = models.PositiveIntegerField(null=True, blank=True)
    rem_vinculos = models.PositiveIntegerField('vínculos com remuneração', null=True, blank=True)
    rem_media = models.PositiveIntegerField('remuneração média (R$)', null=True, blank=True)
    rem_mediana = models.PositiveIntegerField('remuneração mediana (R$)', null=True, blank=True)
    caged_admissoes_12m = models.PositiveIntegerField(null=True, blank=True)
    caged_desligamentos_12m = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = 'emprego por setor'
        verbose_name_plural = 'emprego por setor'
        ordering = ['secao__ordem']


class MovimentoCaged(models.Model):
    mes = models.CharField('mês', max_length=7, unique=True, help_text='AAAA-MM')
    admissoes = models.PositiveIntegerField('admissões')
    desligamentos = models.PositiveIntegerField()

    class Meta:
        verbose_name = 'movimento do CAGED'
        verbose_name_plural = 'movimento do CAGED'
        ordering = ['mes']

    @property
    def saldo(self):
        return self.admissoes - self.desligamentos


class UsoAssistente(models.Model):
    """Uma pergunta ao assistente: camada que respondeu, custo e tempo. Não guarda o texto da pergunta
    nem identificação de anônimo. Também serve de cota diária das camadas 3 e 4 (linhas 'reserva')."""
    usuario = models.CharField(max_length=20, blank=True, help_text='Vazio = anônimo.')
    dia = models.DateField(db_index=True)
    camada = models.PositiveSmallIntegerField(help_text='0 = sem resposta, 1 a 3 = camada que respondeu.')
    motivo = models.CharField(max_length=200, blank=True)
    ms = models.PositiveIntegerField(default=0)
    tokens_in = models.PositiveIntegerField(default=0)
    tokens_out = models.PositiveIntegerField(default=0)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'uso do assistente'
        verbose_name_plural = 'usos do assistente'
        indexes = [models.Index(fields=['dia', 'camada', 'usuario'])]


from .identidade import VERSAO_LEGAL as VERSAO_TERMOS  # noqa: E402  (versão dos termos e da política)


class PerfilUsuario(models.Model):
    """Aceite dos termos e escolhas de comunicação de quem criou conta. Cada escolha é opcional e começa desmarcada."""
    usuario = models.OneToOneField('auth.User', on_delete=models.CASCADE, related_name='perfil')
    aceite_termos_em = models.DateTimeField(null=True, blank=True)
    versao_termos = models.CharField(max_length=20, blank=True)
    comunicacoes = models.BooleanField(default=False, help_text='Novidades e avisos sobre o InvestPOA.')
    boletim_conjuntura = models.BooleanField(default=False, help_text='Boletim de conjuntura por e-mail.')
    email_marketing = models.BooleanField(default=False, help_text='Divulgação de iniciativas, eventos e convites.')
    bairros_boletim = models.ManyToManyField('Bairro', blank=True, related_name='+', help_text='Bairros do boletim: cada um ganha meia página, em quantas páginas forem precisas.')
    negocios_boletim = models.ManyToManyField('Atividade', blank=True, related_name='+', help_text='Negócios (atividades da CNAE) da visão do negócio no boletim: até cinco.')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'perfil de usuário'
        verbose_name_plural = 'perfis de usuários'


class InscricaoBoletim(models.Model):
    """Inscrição por e-mail, sem conta. Só endereços confirmados entram nos disparos."""
    email = models.EmailField(unique=True)
    chave = models.UUIDField(default=uuid4, editable=False, unique=True)
    solicitada_em = models.DateTimeField(null=True)
    confirmada_em = models.DateTimeField(null=True)

    class Meta:
        verbose_name = 'inscrição no boletim'
        verbose_name_plural = 'inscrições no boletim'


class EdicaoBoletim(models.Model):
    """Uma edição mensal do boletim liberada pela gestão. O conteúdo é refeito sozinho quando os dados do mês são atualizados;
    o e-mail, não: cada mês é enviado uma única vez (ver BoletimEnvio)."""
    mes = models.CharField(max_length=7, unique=True, help_text='AAAA-MM do mês a que os dados se referem.')
    conteudo = models.JSONField(default=dict)
    publicada_em = models.DateTimeField(auto_now_add=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-mes']
        verbose_name = 'edição do boletim'
        verbose_name_plural = 'edições do boletim'


class BoletimEnvio(models.Model):
    """Uma edição do boletim de conjuntura já enviada (a chave junta as edições de CAGED e CNPJ), para não repetir o envio."""
    chave = models.CharField(max_length=80, unique=True)
    assunto = models.CharField(max_length=200)
    iniciado_em = models.DateTimeField(auto_now_add=True)
    concluido_em = models.DateTimeField(null=True, blank=True)
    destinatarios = models.PositiveIntegerField(default=0)
    falhas = models.PositiveIntegerField(default=0)
    conteudo = models.JSONField(default=dict, blank=True, help_text='Números e frases enviados, para a página Boletim.')

    class Meta:
        ordering = ['-iniciado_em']
        verbose_name = 'envio do boletim'
        verbose_name_plural = 'envios do boletim'


class AcessoDia(models.Model):
    """Visitas às páginas públicas, somadas por dia e página (pagina='*' = o site todo). Sem IP, sem identificação:
    só contadores. Não conta robôs, a gestão nem a equipe."""
    dia = models.DateField(db_index=True)
    pagina = models.CharField(max_length=40)
    visitas = models.PositiveIntegerField(default=0)
    unicos = models.PositiveIntegerField('visitantes distintos no dia', default=0)
    moveis = models.PositiveIntegerField('visitas pelo celular', default=0)

    class Meta:
        verbose_name = 'acesso por dia'
        verbose_name_plural = 'acessos por dia'
        constraints = [models.UniqueConstraint(fields=['dia', 'pagina'], name='acesso_dia_pagina')]


class VisitanteDia(models.Model):
    """Marca anônima que muda todo dia (não liga um dia ao outro), só para contar visitantes distintos. Apagada em 2 dias."""
    dia = models.DateField(db_index=True)
    marca = models.CharField(max_length=24)
    pagina = models.CharField(max_length=40)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['dia', 'marca', 'pagina'], name='visitante_dia_marca_pagina')]


class EventoDia(models.Model):
    """O que as pessoas consultam no mapa: bairros, atividades (CNAE) e setores escolhidos, somados por dia."""
    TIPOS = [('bairro', 'Bairro'), ('atividade', 'Atividade (CNAE)'), ('setor', 'Setor')]
    dia = models.DateField(db_index=True)
    tipo = models.CharField(max_length=12, choices=TIPOS)
    valor = models.CharField(max_length=12)
    n = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'consulta por dia'
        verbose_name_plural = 'consultas por dia'
        constraints = [models.UniqueConstraint(fields=['dia', 'tipo', 'valor'], name='evento_dia_tipo_valor')]


class ConfigAtualizacao(models.Model):
    """Liga e desliga a atualização automática de cada fonte (uma linha só). Tudo ligado por padrão."""
    auto_caged = models.BooleanField('CAGED (mensal)', default=True)
    auto_cnpj = models.BooleanField('Cadastro CNPJ (mensal)', default=True)
    auto_rais = models.BooleanField('RAIS (anual)', default=True)
    auto_iss = models.BooleanField('ISS (mensal)', default=True)

    class Meta:
        verbose_name = 'configuração da atualização'

    @classmethod
    def obter(cls):
        return cls.objects.get_or_create(pk=1)[0]


class ExecucaoDados(models.Model):
    """Uma execução da atualização de uma fonte (automática ou pedida na gestão), com o resultado e o que foi dito durante a carga."""
    STATUS = [('fila', 'Na fila'), ('rodando', 'Rodando'), ('ok', 'Atualizado'), ('sem_novidade', 'Sem novidade'), ('erro', 'Erro'), ('cancelada', 'Cancelada')]
    fonte = models.CharField(max_length=10)
    origem = models.CharField(max_length=60, help_text="'automática' ou o e-mail de quem pediu.")
    reprocessar = models.BooleanField(default=False, help_text='Refaz a carga da edição que já está no ar (só o cadastro CNPJ).')
    status = models.CharField(max_length=14, choices=STATUS, default='fila')
    criada_em = models.DateTimeField(auto_now_add=True)
    iniciada_em = models.DateTimeField(null=True, blank=True)
    concluida_em = models.DateTimeField(null=True, blank=True)
    resumo = models.CharField(max_length=300, blank=True)
    saida = models.TextField(blank=True)

    class Meta:
        ordering = ['-criada_em']
        verbose_name = 'execução da atualização'
        verbose_name_plural = 'execuções da atualização'




class PontoReferencia(models.Model):
    """Ponto de referência da cidade (hospital, escola, universidade, parque…), do OpenStreetMap. Não é empresa."""
    osm = models.CharField(max_length=20, unique=True)
    categoria = models.CharField(max_length=20, db_index=True)
    nome = models.CharField(max_length=200, blank=True, help_text='Vazio = sem informação.')
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        verbose_name = 'ponto de referência'
        verbose_name_plural = 'pontos de referência'


from .models_trabalho import *  # noqa: E402,F401,F403  (tabelas de trabalho da extração)


class MensagemContato(models.Model):
    """Mensagem enviada pelo formulário de contato do site. Fica guardada para a gestão ler, além de seguir por e-mail."""
    nome = models.CharField(max_length=120)
    email = models.EmailField(max_length=254)
    mensagem = models.TextField(max_length=4000)
    criada_em = models.DateTimeField(auto_now_add=True)
    lida = models.BooleanField(default=False)
    enviada_para = models.CharField('encaminhada para', max_length=500, blank=True)
    erro_envio = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = 'mensagem de contato'
        verbose_name_plural = 'mensagens de contato'
        ordering = ['-criada_em']


class ConfigContato(models.Model):
    """Para onde vão as mensagens do formulário de contato (uma linha só). Vazio = o endereço padrão do servidor (INVESTPOA_CONTATO_DESTINO)."""
    destinos = models.TextField('e-mails que recebem as mensagens', blank=True, help_text='Um por linha ou separados por vírgula.')

    class Meta:
        verbose_name = 'configuração do contato'

    @classmethod
    def obter(cls):
        return cls.objects.get_or_create(pk=1)[0]

    def lista(self):
        """Endereços de destino: os da gestão ou, sem nenhum, o padrão do servidor."""
        from django.conf import settings
        brutos = [x.strip().lower() for linha in (self.destinos or '').splitlines() for x in linha.split(',')]
        unicos = list(dict.fromkeys(x for x in brutos if x))
        return unicos or [settings.CONTATO_DESTINO]
