from django.apps import AppConfig


class GameConfig(AppConfig):
    name = 'game'

    def ready(self):
        from . import checks  # noqa: F401 - registra las comprobaciones de configuración
