from django.urls import include, path

from config.settings import GESTAO_URL
from observatorio import robos

urlpatterns = [
    path('robots.txt', robos.robots_txt),
    path('ai.txt', robos.ai_txt),
    path('.well-known/tdmrep.json', robos.tdmrep_json),
    path(GESTAO_URL, include('observatorio.urls_gestao')),
    path('', include('observatorio.urls')),
]
