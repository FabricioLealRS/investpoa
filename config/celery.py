"""Celery do Invest POA: worker e agendador (beat) rodam como serviços systemd; a fila é o Redis local (INVESTPOA_REDIS_URL)."""
import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
app = Celery('investpoa')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
