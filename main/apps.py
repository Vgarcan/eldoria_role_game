from django.apps import AppConfig


class MainConfig(AppConfig):
    name = 'main'

    def ready(self):
        from . import checks  # noqa: F401 - registra las comprobaciones de despliegue
