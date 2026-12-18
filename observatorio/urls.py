from django.contrib.auth import views as auth
from django.contrib.auth.decorators import login_required
from .auth import EntrarForm
from django.urls import path, reverse_lazy

from . import medicao, views

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('mapa', views.pagina('mapa'), name='mapa'),
    path('bairros', views.pagina('bairros'), name='bairros'),
    path('panorama', views.pagina('panorama'), name='panorama'),
    path('emprego', views.pagina('emprego'), name='emprego'),
    path('setores', views.pagina('setores'), name='setores'),
    path('telao', views.telao, name='telao'),
    path('conjuntura', views.pagina('conjuntura'), name='conjuntura'),
    path('metodologia', views.metodologia, name='metodologia'),
    path('dados/<str:arquivo>.js', views.dados_js, name='dados_js'),
    path('api/bairros', views.api_bairros),
    path('api/bairros/<str:codigo>', views.api_bairro),
    path('api/pontos', views.api_pontos, name='api_pontos'),
    path('api/ranking', views.api_ranking),
    path('api/comparar', views.api_comparar),
    path('api/atividades/<str:cnae>', views.api_atividade),
    path('api/evento', medicao.evento),
    path('api/assistente', views.api_assistente, name='api_assistente'),
    path('entrar', auth.LoginView.as_view(template_name='observatorio/entrar.html', next_page='inicio', authentication_form=EntrarForm,
                                          redirect_authenticated_user=True), name='entrar'),
    path('cadastrar', views.cadastrar, name='cadastrar'),
    path('mudar-senha', login_required(auth.PasswordChangeView.as_view(
        template_name='observatorio/mudar_senha.html', success_url=reverse_lazy('perfil')), login_url='entrar'), name='mudar_senha'),
    path('perfil', views.perfil, name='perfil'),
    path('perfil/confirmar-email/<str:chave>', views.confirmar_email, name='confirmar_email'),
    path('boletim', views.boletins, name='boletins'),
    path('boletim/inscrever', views.boletim_inscrever, name='boletim_inscrever'),
    path('boletim/confirmar/<str:chave>', views.boletim_confirmar, name='boletim_confirmar'),
    path('contato', views.contato, name='contato'),
    path('boletim/bairros', views.boletim_salvar_bairros, name='boletim_bairros'),
    path('boletim/negocios', views.boletim_salvar_negocios, name='boletim_negocios'),
    path('boletim/negocios/buscar', views.boletim_buscar_negocio, name='boletim_buscar_negocio'),
    path('boletim/<str:ed>/negocio.pdf', views.boletim_negocio_pdf, name='boletim_negocio_pdf'),
    path('boletim/<str:ed>/negocio', views.boletim_negocio, name='boletim_negocio'),
    path('boletim/<str:ed>.pdf', views.boletim_pdf, name='boletim_pdf'),
    path('boletim/<str:ed>', views.boletim_ver, name='boletim_ver'),
    path('boletim/cancelar/<str:token>', views.boletim_cancelar, name='boletim_cancelar'),
    path('termos', views.termos, name='termos'),
    path('privacidade', views.privacidade, name='privacidade'),
    path('sair', auth.LogoutView.as_view(next_page='inicio'), name='sair'),
]
