"""Lectura de la configuración desde variables de entorno (sin dependencias)."""
import os
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name: str, default: str = '') -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


def env_int(name: str, default: int) -> int:
    value = os.getenv(name, '').strip()
    try:
        return int(value) if value else default
    except ValueError:
        raise ImproperlyConfigured(f'{name} debe ser un número entero (vale {value!r}).') from None


def database_from_url(url: str) -> dict:
    """`postgres://usuario:clave@host:puerto/nombre?sslmode=require` → una entrada de DATABASES.

    Solo PostgreSQL: SQLite es el valor por defecto cuando no hay URL. El usuario y la clave
    pueden llevar caracteres escapados (%40 para @). Los parámetros de la consulta van a OPTIONS.
    """
    parts = urlsplit(url)
    if parts.scheme not in {'postgres', 'postgresql'}:
        raise ImproperlyConfigured('DATABASE_URL debe empezar por postgres:// (o dejarse vacía para usar SQLite).')
    name = unquote(parts.path.lstrip('/'))
    if not name:
        raise ImproperlyConfigured('DATABASE_URL no dice el nombre de la base de datos (…/nombre).')
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': name,
        'USER': unquote(parts.username or ''),
        'PASSWORD': unquote(parts.password or ''),
        'HOST': parts.hostname or '',
        'PORT': str(parts.port or ''),
        'CONN_MAX_AGE': 60,  # reutiliza la conexión entre peticiones
        'CONN_HEALTH_CHECKS': True,  # y comprueba que sigue viva antes de usarla
        'OPTIONS': dict(parse_qsl(parts.query)),
    }
