"""Imágenes del mundo (mapas, ilustraciones, retratos, objetos): las mismas comprobaciones que la
foto de perfil (`main/images.py`), en WebP y sin recortar. Ningún lado pasa de `MAX_SIDE`: un
mapa más grande no se ve mejor en la pantalla y pesa mucho más; los lugares de dentro tienen su
propio mapa si hace falta más detalle."""
import uuid

from django.core.files.base import ContentFile

from main.images import reencode

MAX_SIDE = 4096


def process_world_image(upload) -> ContentFile:
    return reencode(upload, name=f'{uuid.uuid4().hex}.webp', max_side=MAX_SIDE, quality=88)
