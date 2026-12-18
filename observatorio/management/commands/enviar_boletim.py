"""Boletim mensal de conjuntura, enviado pela Brevo a quem tem conta e marcou o boletim no perfil.

Só envia edições que a gestão publicou. Sem opções gera a prévia em var/boletim_previa.html: nada é enviado.
  --mes AAAA-MM   a edição publicada (padrão: a mais recente publicada)
  --teste EMAIL   envia ao endereço indicado (com a conta de gestão como modelo), sem registrar envio
  --enviar        envia a todos que aceitaram; registra o envio e nunca repete o mesmo mês
  --reenviar      com --enviar: ignora o registro do mês já enviado"""
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from observatorio import boletim as bol
from observatorio import models as m


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--teste', metavar='EMAIL')
        p.add_argument('--enviar', action='store_true')
        p.add_argument('--mes')
        p.add_argument('--reenviar', action='store_true')

    def handle(self, *a, **o):
        publicadas = m.EdicaoBoletim.objects.all()
        edicao = publicadas.filter(mes=o['mes']).first() if o['mes'] else publicadas.first()
        if edicao is None:
            raise CommandError('Nenhuma edição publicada' + (f' para {o["mes"]}' if o['mes'] else '') + '. Publique o mês na gestão do boletim.')
        b = bol.Boletim.de_edicao(edicao)
        pasta = Path(settings.BASE_DIR) / 'var'
        pasta.mkdir(exist_ok=True)
        modelo = get_user_model()(first_name='Prévia', username='previa', pk=0)
        (pasta / 'boletim_previa.html').write_text(bol.html(b, modelo), encoding='utf-8')
        self.stdout.write(f'{b.assunto}\nEdição: {b.chave}\nPrévia: var/boletim_previa.html')
        if o['teste']:
            u = get_user_model().objects.filter(email__iexact=o['teste']).first() or modelo
            bol.enviar_um(b, u, email=o['teste'])
            self.stdout.write(self.style.SUCCESS(f'Teste enviado a {o["teste"]}.'))
            return
        if not o['enviar']:
            self.stdout.write('Nada enviado (use --teste EMAIL ou --enviar).')
            return
        envio, enviado = bol.enviar_edicao(edicao, reenviar=o['reenviar'], aviso=self.stderr.write)
        if not enviado:
            self.stdout.write(f'Edição já enviada em {envio.iniciado_em:%d/%m/%Y %H:%M}: nada a fazer.')
            return
        self.stdout.write(self.style.SUCCESS(f'Enviado a {envio.destinatarios} pessoas; {envio.falhas} falhas.'))
