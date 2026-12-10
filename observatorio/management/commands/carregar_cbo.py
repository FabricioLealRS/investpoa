"""Grava os nomes das ocupações da CBO 2002 (dicionário do MTE, junto do layout do Novo CAGED) para mostrar o nome ao lado do código.

Lê var/fontes/cbo/layout-novo-caged.xlsx. O arquivo só é baixado com --baixar (FTP do MTE, uns 300 KB); sem a opção, nada é baixado.
Só nomes públicos de ocupações são gravados. Uso: carregar_cbo [--baixar]"""
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from observatorio import models as m
from observatorio.extracao import cbo


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--baixar', action='store_true', help='Baixa antes o layout do Novo CAGED (FTP do MTE).')

    def handle(self, *a, **o):
        arquivo = Path(settings.FONTES_DIR) / 'cbo' / cbo.NOME_LOCAL
        if o['baixar']:
            self.stdout.write('Baixando o dicionário da CBO (FTP do MTE)…')
            cbo.baixar(arquivo)
        if not arquivo.exists():
            raise CommandError('Falta var/fontes/cbo/layout-novo-caged.xlsx; rode carregar_cbo --baixar.')
        try:
            nomes = cbo.ler(arquivo)
        except ValueError as erro:
            raise CommandError(str(erro))
        m.ResumoCidade.objects.update_or_create(chave='cbo_nomes', defaults={'dados': {
            'fonte': 'CBO 2002 (MTE), dicionário do Novo CAGED', 'total': len(nomes), 'nomes': nomes}})
        cache.clear()
        self.stdout.write(self.style.SUCCESS(f'{len(nomes)} ocupações gravadas.'))
