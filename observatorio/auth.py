"""Entrada por e-mail (ou usuário) na gestão e na conta. Quem tem o mesmo texto como e-mail e usuário entra normalmente."""
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db.models import Q

from . import seguranca


class EmailOuUsuarioBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kw):
        if not username or password is None:
            return None
        usuario = username.strip()
        for u in get_user_model().objects.filter(Q(email__iexact=usuario) | Q(username__iexact=usuario)).order_by('pk'):
            if u.check_password(password) and self.user_can_authenticate(u):
                return u
        get_user_model()().set_password(password)  # tempo parecido quando o usuário não existe
        return None


class EntrarForm(AuthenticationForm):
    error_messages = {'invalid_login': 'E-mail ou senha incorretos.', 'inactive': 'Esta conta está desativada.'}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields['username'].label = 'E-mail'
        self.fields['username'].widget.attrs.update(autocomplete='username', autofocus=True, placeholder='voce@exemplo.com.br', autocapitalize='none', spellcheck='false')
        self.fields['password'].widget.attrs.update(autocomplete='current-password', placeholder='Sua senha')

    def clean(self):
        # Trava por IP e por conta depois de várias falhas seguidas (nem a senha certa entra durante a trava).
        if self.request is not None:
            minutos = seguranca.minutos_de_trava_login(self.data.get('username'), seguranca.ip_do_cliente(self.request))
            if minutos:
                raise ValidationError(f'Muitas tentativas de entrada. Tente de novo em {minutos} minutos.', code='trava')
        return super().clean()
