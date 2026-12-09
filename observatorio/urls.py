from django.urls import path

from . import views

urlpatterns = [
    path('', views.pagina('index'), name='inicio'),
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
    path('api/ranking', views.api_ranking),
    path('api/comparar', views.api_comparar),
    path('api/atividades/<str:cnae>', views.api_atividade),
    path('api/assistente', views.api_assistente),
]
