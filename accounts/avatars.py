"""Foto de perfil: se valida y se recodifica antes de guardarla.

Recodificar (en vez de guardar el archivo subido tal cual) elimina los metadatos, como la
ubicación GPS que guardan muchas fotos de móvil, y garantiza que lo que se sirve es una imagen
WebP cuadrada y pequeña, nunca otro tipo de archivo disfrazado.
"""
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000          # 40 Mpx: más que cualquier foto de móvil; frena «bombas»
ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}
SIZE = 256


class AvatarError(ValueError):
    """La imagen no se puede usar. `code`: too_big, format o invalid."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def process_avatar(upload) -> ContentFile:
    if upload.size > MAX_UPLOAD_BYTES:
        raise AvatarError('too_big')
    upload.seek(0)
    try:
        with Image.open(upload) as image:
            if image.format not in ALLOWED_FORMATS:
                raise AvatarError('format')
            if image.width * image.height > MAX_PIXELS:
                raise AvatarError('too_big')
            image = ImageOps.exif_transpose(image)          # respeta la orientación de la cámara
            image = ImageOps.fit(image.convert('RGBA'), (SIZE, SIZE), Image.Resampling.LANCZOS)
            out = BytesIO()
            image.save(out, 'WEBP', quality=85, method=6)
    except AvatarError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise AvatarError('invalid') from error
    return ContentFile(out.getvalue(), name='avatar.webp')
