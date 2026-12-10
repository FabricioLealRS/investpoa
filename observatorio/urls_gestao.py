from django.contrib.auth import views as auth

from django.urls import path

from . import views_gestao as v
from .auth import EntrarForm

urlpatterns = [
    path('', v.painel, name='gestao_painel'),
    path('carregar', v.carregar, name='gestao_carregar'),
    path('usuarios', v.usuario_criar, name='gestao_usuario_criar'),
    path('usuarios/<int:pk>/alternar', v.usuario_alternar, name='gestao_usuario_alternar'),
    path('entrar', auth.LoginView.as_view(template_name='gestao/entrar.html', authentication_form=EntrarForm, redirect_authenticated_user=True), name='gestao_entrar'),
    path('sair', auth.LogoutView.as_view(), name='gestao_sair'),
]
