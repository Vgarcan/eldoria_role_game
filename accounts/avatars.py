"""Foto de perfil: cuadrada, pequeña y en WebP, sin metadatos. La validación y la recodificación
son las de todas las imágenes subidas (`main/images.py`)."""
from django.core.files.base import ContentFile

from main.images import ImageUploadError, reencode

SIZE = 256
AvatarError = ImageUploadError


def process_avatar(upload) -> ContentFile:
    return reencode(upload, name='avatar.webp', square=SIZE)
