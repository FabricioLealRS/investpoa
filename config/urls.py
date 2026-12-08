from django.urls import include, path

from config.settings import GESTAO_URL

urlpatterns = [
    path(GESTAO_URL, include('observatorio.urls_gestao')),
    path('', include('observatorio.urls')),
]
