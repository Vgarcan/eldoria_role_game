"""Foto de perfil: se valida y se recodifica antes de guardarla.

Recodificar (en vez de guardar el archivo subido tal cual) elimina los metadatos, como la
ubicación GPS que guardan muchas fotos de móvil, y garantiza que lo que se sirve es una imagen
WebP cuadrada y pequeña, nunca otro tipo de archivo disfrazado.

Memoria (B3): un PNG de pocos KB puede tener decenas de megapíxeles, y descodificarlo entero
ocupa cientos de MB. Por eso las fotos JPG se descodifican ya reducidas (hasta 1/8) y el resto
de formatos tiene un tope de píxeles más bajo. Además, se recorta antes de convertir de modo o de
girar, para no copiar la imagen entera más de una vez.
"""
from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000          # JPG: 40 Mpx, más que cualquier foto de móvil; frena «bombas»
MAX_PIXELS_OTHER = 16_000_000    # PNG, WebP y GIF se descodifican enteros: 16 Mpx (4000 × 4000)
ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}
SIZE = 256
EXIF_ORIENTATION = 0x0112
# Giro que pide la orientación de la cámara (la misma tabla que ImageOps.exif_transpose).
TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


class AvatarError(ValueError):
    """La imagen no se puede usar. `code`: too_big, too_many_pixels, format o invalid."""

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
            limit = MAX_PIXELS if image.format == 'JPEG' else MAX_PIXELS_OTHER
            if image.width * image.height > limit:
                raise AvatarError('too_many_pixels')
            orientation = image.getexif().get(EXIF_ORIENTATION)
            if image.format == 'JPEG':
                image.draft('RGB', (SIZE, SIZE))            # descodifica ya reducida, sin bajar de SIZE
            if image.mode not in ('RGB', 'RGBA', 'L', 'LA'):  # paleta, CMYK…: reducirlas así iría a lo bruto
                image = image.convert('RGBA')
            # El recorte centrado y cuadrado es el mismo antes o después de girar: se gira ya pequeña.
            image = ImageOps.fit(image, (SIZE, SIZE), Image.Resampling.LANCZOS)
            if method := TRANSPOSE.get(orientation):
                image = image.transpose(method)              # respeta la orientación de la cámara
            out = BytesIO()
            image.convert('RGBA').save(out, 'WEBP', quality=85, method=6)
    except AvatarError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise AvatarError('invalid') from error
    return ContentFile(out.getvalue(), name='avatar.webp')
