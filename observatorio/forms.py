import re
import secrets
import time

from django import forms
from django.core import signing
from django.core.cache import caches
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import VERSAO_TERMOS, PerfilUsuario


class PreferenciasForm(forms.ModelForm):
    class Meta:
        model = PerfilUsuario
        fields = ('comunicacoes', 'boletim_conjuntura', 'email_marketing')
        labels = {
            'comunicacoes': 'Comunicações: novidades e avisos sobre o InvestPOA (novos dados, novas funções)',
            'boletim_conjuntura': 'Boletim de conjuntura: resumo periódico da economia de Porto Alegre por e-mail',
            'email_marketing': 'E-mail de divulgação: convites, eventos e iniciativas dos realizadores do InvestPOA',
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


class PerfilForm(forms.Form):
    """Dados da conta (nome e e-mail) e os acordos de comunicação, numa página só."""
    first_name = forms.CharField(label='Nome', max_length=150)
    email = forms.EmailField(label='E-mail')
    comunicacoes = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['comunicacoes'])
    boletim_conjuntura = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['boletim_conjuntura'])
    email_marketing = forms.BooleanField(required=False, label=PreferenciasForm.Meta.labels['email_marketing'])

    def __init__(self, usuario, perfil, *a, **kw):
        self.usuario, self.perfil = usuario, perfil
        kw.setdefault('initial', {'first_name': usuario.first_name, 'email': usuario.email, 'comunicacoes': perfil.comunicacoes,
                                  'boletim_conjuntura': perfil.boletim_conjuntura, 'email_marketing': perfil.email_marketing})
        super().__init__(*a, **kw)
        self.fields['first_name'].widget.attrs['autocomplete'] = 'name'
        self.fields['email'].widget.attrs['autocomplete'] = 'email'

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if get_user_model().objects.filter(username__iexact=email).exclude(pk=self.usuario.pk).exists():
            raise forms.ValidationError('Já existe uma conta com este e-mail.')
        return email

    def save(self):
        """Grava nome e acordos. O e-mail não muda aqui: se for outro, devolve o novo endereço para a confirmação por chave."""
        d, u, p = self.cleaned_data, self.usuario, self.perfil
        u.first_name = d['first_name']
        u.save()
        for campo in ('comunicacoes', 'boletim_conjuntura', 'email_marketing'):
            setattr(p, campo, d[campo])
        p.save()
        return d['email'] if d['email'] != (u.email or '').lower() else None


# Sinais de spam em formulário de contato: links e convites para chamar em mensageiros.
SPAM = re.compile(r'https?://|www\.|\bt\.me/|telegram|whats\s*app\s*me|crypto|bitcoin|casino|\bseo\b', re.I)


class ContatoForm(forms.Form):
    nome = forms.CharField(label='Nome', max_length=120, widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    email = forms.EmailField(label='Seu e-mail', max_length=254, widget=forms.EmailInput(attrs={'autocomplete': 'email'}))
    mensagem = forms.CharField(label='Mensagem', min_length=10, max_length=4000,
                               widget=forms.Textarea(attrs={'rows': 4}))
    # Antirrobô: "website" é uma armadilha (pessoas não veem nem preenchem) e "carimbo" marca quando o formulário foi aberto.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}))
    carimbo = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['carimbo'] = signing.dumps({'t': int(time.time()), 'n': secrets.token_hex(8)}, salt='contato-carimbo')

    def parece_robo(self):
        d = self.cleaned_data
        if d.get('website'):
            return True
        try:
            carimbo = signing.loads(d.get('carimbo') or '', salt='contato-carimbo', max_age=6 * 3600)
            aberto, nonce = carimbo['t'], carimbo['n']
        except (signing.BadSignature, TypeError, KeyError):
            return True
        if time.time() - aberto < 4:
            return True
        # Cada carimbo vale para um único envio: reaproveitar o mesmo carimbo é coisa de robô.
        if not caches['seguranca'].add(f'contato:carimbo:{nonce}', 1, 6 * 3600):
            return True
        return bool(SPAM.search(f"{d.get('nome', '')} {d.get('mensagem', '')}"))
