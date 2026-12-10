"""Comprobaciones de despliegue propias (`manage.py check --deploy`), además de las de Django."""
from django.conf import settings
from django.core import checks

from . import turnstile


@checks.register(checks.Tags.security, deploy=True)  # «database» solo corre con --database
def production_database(app_configs, **kwargs):
    if settings.DATABASES['default']['ENGINE'].endswith('sqlite3'):
        return [checks.Warning(
            'La base de datos es SQLite: sirve para una sola persona, pero no serializa de verdad dos '
            'turnos simultáneos de la misma partida (H4).',
            hint='Usa PostgreSQL con DATABASE_URL=postgres://… (guía operativa, sección 15).',
            id='main.W001',
        )]
    return []


@checks.register(checks.Tags.caches, deploy=True)
def shared_cache(app_configs, **kwargs):
    if settings.CACHES['default']['BACKEND'].endswith('LocMemCache'):
        return [checks.Warning(
            'La caché es propia de cada proceso: con varios procesos del servidor, los límites de '
            'intentos de login, registro y recuperación de contraseña no se comparten.',
            hint='Pon DJANGO_CACHE=db y ejecuta `manage.py createcachetable`.',
            id='main.W002',
        )]
    return []


def pending_ogl_lines() -> int:
    """Líneas de LICENSE-OGL.txt que siguen marcadas como pendientes."""
    path = settings.BASE_DIR / 'LICENSE-OGL.txt'
    if not path.exists():
        return -1
    return path.read_text(encoding='utf-8').count('[PENDIENTE')


@checks.register('legal', deploy=True)
def ogl_license(app_configs, **kwargs):
    pending = pending_ogl_lines()
    if pending:
        return [checks.Warning(
            'Falta LICENSE-OGL.txt.' if pending < 0 else
            f'La Sección 15 de la OGL tiene {pending} líneas pendientes: no se puede publicar así (H8).',
            hint='Cópialas de la Sección 15 de Aventuras Épicas (docs/legal/ogl.md).',
            id='main.W004',
        )]
    return []


@checks.register(checks.Tags.mail, deploy=True)
def sender_address(app_configs, **kwargs):
    if settings.DEFAULT_FROM_EMAIL.rstrip('>').endswith('@localhost'):
        return [checks.Warning(
            'El remitente de los correos es una dirección @localhost: muchos servidores los rechazarán.',
            hint='Define DJANGO_DEFAULT_FROM_EMAIL con una dirección de tu dominio.',
            id='main.W003',
        )]
    return []


@checks.register(checks.Tags.security, deploy=True)
def turnstile_keys(app_configs, **kwargs):
    if not turnstile.enabled():
        return [checks.Warning(
            'La entrada a la web no tiene Turnstile: cualquier programa puede pedir todas las páginas.',
            hint='Define TURNSTILE_SITE_KEY y TURNSTILE_SECRET_KEY con las claves del widget de Cloudflare '
                 '(guía operativa, sección 15).',
            id='main.W005',
        )]
    if turnstile.uses_test_keys():
        return [checks.Warning(
            'Turnstile usa claves de prueba de Cloudflare: la comprobación no protege nada.',
            hint='Pon las claves del widget de tu dominio en TURNSTILE_SITE_KEY y TURNSTILE_SECRET_KEY.',
            id='main.W006',
        )]
    return []
