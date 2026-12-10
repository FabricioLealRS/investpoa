from django.apps import AppConfig


class ObservatorioConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'observatorio'
    verbose_name = 'InvestPOA'

    def ready(self):
        from . import sinais  # noqa: F401  (trava de login)
