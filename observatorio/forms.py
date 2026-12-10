from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import VERSAO_TERMOS, PerfilUsuario


class PreferenciasForm(forms.ModelForm):
    class Meta:
        model = PerfilUsuario
        fields = ('comunicacoes', 'boletim_conjuntura', 'email_marketing')
        labels = {
            'comunicacoes': 'Comunicações: novidades e avisos sobre o Invest POA (novos dados, novas funções)',
            'boletim_conjuntura': 'Boletim de conjuntura: resumo periódico da economia de Porto Alegre por e-mail',
            'email_marketing': 'E-mail de divulgação: convites, eventos e iniciativas dos realizadores do Invest POA',
        }


class CadastroForm(UserCreationForm):
    """Conta pública: nome, e-mail e senha. O e-mail é também o nome de usuário."""
    class Meta:
        model = get_user_model()
        fields = ('first_name', 'email')
        labels = {'first_name': 'Nome', 'email': 'E-mail'}

    aceite = forms.BooleanField(required=True, label='Li e aceito os Termos de uso e a Política de privacidade',
                                error_messages={'required': 'É preciso aceitar os termos para criar a conta.'})
    comunicacoes = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['comunicacoes'])
    boletim_conjuntura = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['boletim_conjuntura'])
    email_marketing = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['email_marketing'])

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields['first_name'].required = True
        self.fields['email'].required = True
        self.fields['first_name'].widget.attrs.update(autocomplete='name', autofocus=True)
        self.fields['email'].widget.attrs.update(autocomplete='email')
        self.order_fields(['first_name', 'email', 'password1', 'password2', 'aceite', 'comunicacoes', 'boletim_conjuntura', 'email_marketing'])

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if get_user_model().objects.filter(username__iexact=email).exists():
            raise forms.ValidationError('Já existe uma conta com este e-mail.')
        return email

    def save(self, commit=True):
        u = super().save(commit=False)
        u.username = u.email
        if commit:
            u.save()
            d = self.cleaned_data
            PerfilUsuario.objects.update_or_create(usuario=u, defaults=dict(
                aceite_termos_em=timezone.now(), versao_termos=VERSAO_TERMOS, comunicacoes=d['comunicacoes'],
                boletim_conjuntura=d['boletim_conjuntura'], email_marketing=d['email_marketing']))
        return u
