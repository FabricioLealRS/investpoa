"""Esvazia as tabelas de trabalho da extração (estabelecimentos, empresas, Simples, CNEFE, eixos, setores do Censo e cache de geocodificação).
Rode depois de `agregar_empresas`: o site só usa os agregados por bairro. Uso: limpar_trabalho [--manter-geocodificacao]"""
from django.core.management.base import BaseCommand

from observatorio import models as m


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--manter-geocodificacao', action='store_true', help='Mantém CNEFE, eixos e o cache de endereços (úteis na próxima carga).')

    def handle(self, *a, **o):
        modelos = [m.EstabelecimentoTrabalho, m.EmpresaTrabalho, m.SimplesTrabalho]
        if not o['manter_geocodificacao']:
            modelos += [m.EnderecoCNEFE, m.EixoLogradouro, m.GeocodificacaoEndereco, m.SetorCensitario]
        for modelo in modelos:
            n, _ = modelo.objects.all().delete()
            self.stdout.write(f'{modelo.__name__}: {n:,} apagados.')
