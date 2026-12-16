"""Boletim mensal de conjuntura, enviado pela Brevo a quem aceitou no perfil ou confirmou a inscrição por e-mail.

Sem opções só gera a prévia em var/boletim_previa.html: nada é enviado.
  --teste EMAIL   envia ao endereço indicado (com a conta de gestão como modelo), sem registrar envio
  --enviar        envia a todos que aceitaram; registra a edição e não repete a mesma edição
  --se-novo       com --enviar: só segue se CAGED e CNPJ trouxerem edição ainda não enviada (para rodar depois das cargas)
  --reenviar      com --enviar: ignora o registro da edição já enviada"""
import time
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from observatorio import boletim as bol
from observatorio import models as m


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--teste', metavar='EMAIL')
        p.add_argument('--enviar', action='store_true')
        p.add_argument('--se-novo', action='store_true')
        p.add_argument('--reenviar', action='store_true')

    def handle(self, *a, **o):
        try:
            b = bol.montar()
        except RuntimeError as e:
            raise CommandError(str(e))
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
        envio, novo = m.BoletimEnvio.objects.get_or_create(chave=b.chave, defaults={'assunto': b.assunto})
        envio.assunto = b.assunto
        envio.conteudo = b.conteudo()
        envio.save()
        b.envio_id = envio.pk
        if not novo and not o['reenviar']:
            self.stdout.write(f'Edição já enviada em {envio.iniciado_em:%d/%m/%Y %H:%M}: nada a fazer.')
            return
        alvo = bol.destinatarios()
        ok = falhas = 0
        for u in alvo:
            try:
                bol.enviar_um(b, u)
                ok += 1
            except Exception as e:  # um endereço ruim não derruba o lote
                falhas += 1
                self.stderr.write(f'Falhou para o destinatário {type(u).__name__} #{u.pk}: {type(e).__name__}')
            time.sleep(0.1)
        envio.destinatarios, envio.falhas, envio.concluido_em = ok, falhas, timezone.now()
        envio.save()
        self.stdout.write(self.style.SUCCESS(f'Enviado a {ok} pessoas; {falhas} falhas.'))
