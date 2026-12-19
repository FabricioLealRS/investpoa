from django.contrib.auth import views as auth
from django.urls import path

from . import views_gestao as v
from .auth import EntrarForm

urlpatterns = [
    path('', v.painel, name='gestao_painel'),
    path('uso', v.uso, name='gestao_uso'),
    path('re', v.re, name='gestao_re'),
    path('usuarios', v.usuarios, name='gestao_usuarios'),
    path('usuarios/criar', v.usuario_criar, name='gestao_usuario_criar'),
    path('usuarios/<int:pk>/alternar', v.usuario_alternar, name='gestao_usuario_alternar'),
    path('boletim', v.boletim, name='gestao_boletim'),
    path('boletim/<str:mes>/previa', v.boletim_previa, name='gestao_boletim_previa'),
    path('boletim/<str:mes>/publicar', v.boletim_publicar, name='gestao_boletim_publicar'),
    path('boletim/<str:mes>/excluir', v.boletim_excluir, name='gestao_boletim_excluir'),
    path('boletim/<str:mes>/teste', v.boletim_teste, name='gestao_boletim_teste'),
    path('boletim/<str:mes>/enviar', v.boletim_enviar, name='gestao_boletim_enviar'),
    path('novidades', v.novidades, name='gestao_novidades'),
    path('mensagens', v.mensagens, name='gestao_mensagens'),
    path('mensagens/destinos', v.mensagens_config, name='gestao_mensagens_config'),
    path('mensagens/<int:pk>/lida', v.mensagem_lida, name='gestao_mensagem_lida'),
    path('mensagens/<int:pk>/excluir', v.mensagem_excluir, name='gestao_mensagem_excluir'),
    path('dados', v.dados, name='gestao_dados'),
    path('dados/<str:fonte>/atualizar', v.atualizar_agora, name='gestao_atualizar'),
    path('dados/execucao/<int:pk>/cancelar', v.cancelar_execucao, name='gestao_cancelar'),
    path('dados/<str:fonte>/incompletos', v.limpar_incompletos, name='gestao_incompletos'),
    path('dados/<str:fonte>/automatico', v.automatico, name='gestao_automatico'),
    path('dados/execucao/<int:pk>', v.execucao, name='gestao_execucao'),
    path('conta', v.conta, name='gestao_conta'),
    path('conta/pedir-codigo', v.conta_pedir_codigo, name='gestao_conta_pedir'),
    path('conta/confirmar', v.conta_confirmar, name='gestao_conta_confirmar'),
    path('entrar', auth.LoginView.as_view(template_name='gestao/entrar.html', authentication_form=EntrarForm, redirect_authenticated_user=True), name='gestao_entrar'),
    path('sair', auth.LogoutView.as_view(), name='gestao_sair'),
]
