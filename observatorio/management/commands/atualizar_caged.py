"""Atualização mensal do CAGED num comando só: relê os arquivos do Novo CAGED que já estão em var/fontes/caged (carregar_caged) e regrava os
arquivos de dados do site em extracao/saida (exportar_dados).

O download só acontece se pedido com --baixar (chama baixar_fontes caged --meses-caged N). Sem a opção, nada é baixado.
Uso: atualizar_caged [--baixar] [--meses-caged 21] [--sem-exportar]"""
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--baixar', action='store_true', help='Baixa antes os meses do CAGED que faltam (FTP do MTE).')
        p.add_argument('--meses-caged', type=int, default=21, help='Com --baixar: quantos meses para trás, a partir do mês atual.')
        p.add_argument('--sem-exportar', action='store_true', help='Não regrava extracao/saida/*.js.')

    def handle(self, *a, **o):
        if o['baixar']:
            self.stdout.write('Baixando o CAGED…')
            call_command('baixar_fontes', 'caged', meses_caged=o['meses_caged'], stdout=self.stdout, stderr=self.stderr)
        self.stdout.write('Carregando o CAGED…')
        call_command('carregar_caged', stdout=self.stdout, stderr=self.stderr)
        if not o['sem_exportar']:
            call_command('exportar_dados', stdout=self.stdout, stderr=self.stderr)
        self.stdout.write(self.style.SUCCESS('CAGED atualizado.'))
