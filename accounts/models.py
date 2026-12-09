import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


def avatar_path(instance, filename):
    # Nombre aleatorio: no revela el nombre original del archivo ni permite adivinar otros.
    return f'avatars/{uuid.uuid4().hex}.webp'


class User(AbstractUser):
    """Usuario propio del proyecto (AUTH_USER_MODEL).

    Se define antes de la primera migración para poder ampliarlo sin
    migraciones difíciles. El email es único porque es el identificador de
    acceso con allauth.
    """

    email = models.EmailField('correo electrónico', unique=True)
    # Idioma de todo el juego para este usuario: la web y el Maestro de Juego. Se fija al
    # registrarse (el idioma con el que veía la web) y se cambia en los ajustes del perfil.
    language = models.CharField('idioma', max_length=5, choices=settings.LANGUAGES,
                                default=settings.LANGUAGE_CODE)
    # Siempre WebP cuadrado de 256 px, recodificado (sin metadatos como la ubicación GPS).
    avatar = models.ImageField('foto', upload_to=avatar_path, blank=True)
