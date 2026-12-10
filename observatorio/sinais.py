"""Liga o login do Django à trava de tentativas (ver seguranca.py)."""
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from . import seguranca as seg


@receiver(user_login_failed)
def _falhou(sender, credentials, request=None, **kw):
    if request is not None:
        seg.registrar_falha_login((credentials or {}).get('username'), seg.ip_do_cliente(request))


@receiver(user_logged_in)
def _entrou(sender, request, user, **kw):
    if request is not None:
        seg.limpar_falhas_login(getattr(user, 'email', '') or user.get_username(), seg.ip_do_cliente(request))
        seg.limpar_falhas_login(user.get_username(), None)
