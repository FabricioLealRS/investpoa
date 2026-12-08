from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from observatorio import carga


class Command(BaseCommand):
    help = ('Carrega no banco os dados agregados gerados por extracao/gerar_*.py '
            '(dados.js, territorial.js e emprego.js) e limpa o cache.')

    def add_arguments(self, parser):
        parser.add_argument('--pasta', default=str(settings.DADOS_GERADOS), help='Pasta com os três arquivos .js.')

    def handle(self, *args, **opcoes):
        try:
            r = carga.carregar(opcoes['pasta'])
        except FileNotFoundError as erro:
            raise CommandError(f'Arquivo não encontrado: {erro.filename}')
        self.stdout.write(self.style.SUCCESS(
            f"Mapa: {r['mapa'][0]} bairros, {r['mapa'][1]} linhas bairro×atividade. "
            f"Panorama: {r['panorama'][1]} linhas de série. Emprego: {r['emprego']} bairros."))
