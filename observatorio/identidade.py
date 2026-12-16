"""Nome do produto e dados do controlador dos dados pessoais, num lugar só.

O nome do produto ainda pode mudar: troque INVESTPOA_NOME_PRODUTO no .env (ou o padrão abaixo) e as páginas
legais, que leem daqui, acompanham. Os dados do controlador vêm do cadastro público do CNPJ na Receita Federal
(conferido em 10/12/2026); se mudarem, ajuste só este arquivo.

Variáveis do .env:
  INVESTPOA_NOME_PRODUTO          nome exibido do produto (padrão InvestPOA)
  INVESTPOA_NOME_ASSISTENTE       nome da assistente (padrão IA Rê)
  INVESTPOA_ENCARREGADO_NOME      nome do encarregado pelo tratamento de dados pessoais (art. 41 da LGPD)
  INVESTPOA_CONTATO_PRIVACIDADE   e-mail do encarregado / canal de privacidade (já existia)
"""
import os

from django.conf import settings

PRODUTO = {
    'nome': os.environ.get('INVESTPOA_NOME_PRODUTO', '').strip() or 'InvestPOA',
    'assistente': os.environ.get('INVESTPOA_NOME_ASSISTENTE', '').strip() or 'IA Rê',
}

CONTROLADOR = {
    'razao_social': 'Associação Fundo Patrimonial dos Egressos da UFRGS',
    'nome_fantasia': 'Fundo Amanhã',
    'cnpj': '46.463.381/0001-46',
    'natureza': 'associação privada sem fins lucrativos, organização gestora de fundo patrimonial',
    'endereco': 'Travessa São José, 455, 3º andar, bairro Navegantes, Porto Alegre/RS, CEP 90240-200',
    'foro': 'Porto Alegre/RS',
}

# Versão e vigência dos textos legais. Mudou o texto de forma relevante: troque as duas (o cadastro grava a versão aceita).
VERSAO_LEGAL = '2026-12-10'
VIGENCIA_LEGAL = '10 de dezembro de 2026'


def encarregado():
    return {
        'nome': os.environ.get('INVESTPOA_ENCARREGADO_NOME', '').strip(),
        'email': getattr(settings, 'CONTATO_PRIVACIDADE', ''),
    }
