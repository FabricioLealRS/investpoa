from django.core.management.base import BaseCommand

from observatorio import seguranca as seg


class Command(BaseCommand):
    help = 'Libera um IP bloqueado pelo limite de requisições: desbloquear_ip 203.0.113.7'

    def add_arguments(self, parser):
        parser.add_argument('ip')

    def handle(self, *args, ip, **opts):
        seg.desbloquear_ip(ip)
        self.stdout.write(f'IP {ip} liberado.')
