"""Grava em extracao/saida/ (ou na pasta indicada) os três arquivos de dados agregados montados a partir do banco: dados.js, territorial.js e
emprego.js. Serve para manter a cópia do repositório igual ao que o site mostra depois de uma recarga das fontes (carregar_dados lê esses arquivos).
Uso: exportar_dados [--pasta extracao/saida]"""
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand

from observatorio import payloads


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--pasta', default=str(Path(settings.BASE_DIR) / 'extracao' / 'saida'))

    def handle(self, *a, **o):
        pasta = Path(o['pasta'])
        pasta.mkdir(parents=True, exist_ok=True)
        cache.clear()
        for arquivo in payloads.CONSTRUTORES:
            texto = payloads.js(arquivo)
            (pasta / f'{arquivo}.js').write_text(texto, encoding='utf-8')
            self.stdout.write(f'  {arquivo}.js: {len(texto.encode()):,} bytes')
        self.stdout.write(self.style.SUCCESS(f'Dados exportados para {pasta}.'))
