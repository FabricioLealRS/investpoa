"""Tabelas de trabalho da extração (método copiado de outra plataforma, só o que o Invest POA precisa).

Servem para achar o bairro de cada empresa e depois são esvaziadas (`manage.py limpar_trabalho`). Mesmo assim:
nada de nome, CNPJ, telefone ou e-mail. A empresa é identificada só por uma chave embaralhada (hash com sal aleatório de cada carga),
que existe para juntar estabelecimento, porte e Simples. O que sai daqui para o site são sempre contagens por bairro."""
from django.contrib.gis.db import models as gis
from django.db import models


class LimiteMunicipal(models.Model):
    geom = gis.MultiPolygonField(srid=4326)
    referencia = models.CharField(max_length=60, blank=True)

    class Meta:
        verbose_name = 'limite municipal'
        verbose_name_plural = 'limite municipal'


class EnderecoCNEFE(models.Model):
    """Endereço do CNEFE (IBGE, Censo 2022) com coordenada: base da geocodificação por CEP e número."""
    cep = models.CharField(max_length=8, db_index=True)
    num_endereco = models.CharField(max_length=12, blank=True)
    longitude = models.FloatField()
    latitude = models.FloatField()
    nv_geo_coord = models.SmallIntegerField(null=True, help_text='Precisão da coordenada na origem: 1 = ponto do endereço, até 6 = localidade.')

    class Meta:
        indexes = [models.Index(fields=['cep', 'num_endereco'], name='obs_cnefe_cep_num')]


class EixoLogradouro(models.Model):
    """Segmento do eixo de logradouro (DataPOA) com a numeração ímpar e par inicial e final."""
    cdlog = models.CharField(max_length=20, db_index=True)
    tipo = models.CharField(max_length=20, blank=True)
    nome = models.CharField(max_length=200, blank=True)
    imp_ini = models.IntegerField(default=0)
    imp_fin = models.IntegerField(default=0)
    par_ini = models.IntegerField(default=0)
    par_fin = models.IntegerField(default=0)
    geom = gis.LineStringField(srid=4326)


class GeocodificacaoEndereco(models.Model):
    """Cache da geocodificação local: cada endereço distinto é resolvido uma vez."""
    PRECISOES = [('ponto_exato', 'Ponto exato'), ('face_logradouro', 'Face de logradouro'), ('cep', 'Centro do CEP')]
    cep = models.CharField(max_length=8, blank=True)
    numero = models.CharField(max_length=20, blank=True)
    cod_logradouro = models.CharField(max_length=20, blank=True)
    logradouro = models.CharField(max_length=300, blank=True)
    geom = gis.PointField(srid=4326)
    precisao = models.CharField(max_length=20, choices=PRECISOES)
    metodo = models.CharField(max_length=40)
    confianca = models.DecimalField(max_digits=4, decimal_places=3)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['cep', 'numero', 'cod_logradouro', 'logradouro'], name='uniq_geocodificacao')]


class EstabelecimentoTrabalho(models.Model):
    """Estabelecimento de Porto Alegre da edição carregada do CNPJ. Sem nome, sem CNPJ e sem contato."""
    competencia = models.CharField(max_length=7)
    chave = models.CharField(max_length=16, db_index=True, help_text='Hash da raiz do CNPJ com sal desta carga.')
    matriz = models.BooleanField(default=True, help_text='Identificador matriz (1) ou filial (2) do arquivo de estabelecimentos.')
    situacao = models.CharField(max_length=2)
    motivo_situacao = models.CharField(max_length=2, blank=True, help_text='Código do motivo da situação cadastral (tabela Motivos da Receita).')
    data_situacao = models.DateField(null=True)
    data_inicio = models.DateField(null=True)
    cnae = models.CharField(max_length=7, blank=True)
    cep = models.CharField(max_length=8, blank=True)
    tipo_logradouro = models.CharField(max_length=40, blank=True)
    logradouro = models.CharField(max_length=300, blank=True)
    numero = models.CharField(max_length=20, blank=True)
    geom = gis.PointField(srid=4326, null=True)
    geo_precisao = models.CharField(max_length=20, blank=True)
    bairro_codigo = models.CharField(max_length=10, blank=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['cep', 'numero'], name='obs_estab_cep_num')]


class EmpresaTrabalho(models.Model):
    chave = models.CharField(max_length=16, unique=True)
    porte = models.CharField(max_length=2, blank=True)
    natureza = models.CharField(max_length=4, blank=True, help_text='Natureza jurídica (código de 4 dígitos da Receita).')
    capital_social = models.DecimalField(max_digits=18, decimal_places=2, null=True)


class SimplesTrabalho(models.Model):
    chave = models.CharField(max_length=16, unique=True)
    opcao_simples = models.CharField(max_length=1, blank=True)
    data_opcao_simples = models.DateField(null=True)
    data_exclusao_simples = models.DateField(null=True)
    opcao_mei = models.CharField(max_length=1, blank=True)
    data_opcao_mei = models.DateField(null=True)
    data_exclusao_mei = models.DateField(null=True)


class SetorCensitario(models.Model):
    """Setor censitário de Porto Alegre com as variáveis do Censo 2022 que o Invest POA usa. Serve ao rateio por área para os bairros."""
    codigo = models.CharField(max_length=15, unique=True)
    bairro_ibge = models.CharField(max_length=10, blank=True)
    pessoas = models.FloatField(null=True, help_text='V0001 (arquivo básico).')
    domicilios = models.FloatField(default=0, help_text='V0007 (arquivo básico).')
    responsaveis = models.FloatField(default=0, help_text='V06001: responsáveis por domicílio (renda).')
    massa_renda = models.FloatField(default=0, help_text='V06001 × V06004: soma da renda dos responsáveis.')
    pop_20a59 = models.FloatField(default=0, help_text='V01035 a V01039 (demografia): pessoas de 20 a 59 anos.')
    pop_com_idade = models.FloatField(default=0, help_text='V0001 dos setores que têm as cinco faixas de idade.')
    geom = gis.MultiPolygonField(srid=4326, null=True)
