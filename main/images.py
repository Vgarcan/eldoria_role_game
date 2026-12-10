"""Imágenes subidas por los usuarios: se validan y se recodifican antes de guardarlas.

Lo usan la foto de perfil (`accounts/avatars.py`) y las imágenes del mundo (`world/images.py`),
desde los ajustes, el taller y el admin.

Recodificar (en vez de guardar el archivo subido tal cual) elimina los metadatos, como la
ubicación GPS que guardan muchas fotos de móvil, y garantiza que lo que se sirve es una imagen
WebP, nunca otro tipo de archivo disfrazado. No se admite SVG: puede llevar código.

Memoria (B3): un PNG de pocos KB puede tener decenas de megapíxeles, y descodificarlo entero
ocupa cientos de MB. Por eso las fotos JPG se descodifican ya reducidas (hasta 1/8) y el resto
de formatos tiene un tope de píxeles más bajo. Además, se reduce antes de convertir de modo o de
girar, para no copiar la imagen entera más de una vez.
"""
from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000          # JPG: 40 Mpx, más que cualquier foto de móvil; frena «bombas»
MAX_PIXELS_OTHER = 16_000_000    # PNG, WebP y GIF se descodifican enteros: 16 Mpx (4000 × 4000)
ALLOWED_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF'}
ACCEPT = 'image/jpeg,image/png,image/webp,image/gif'  # para el `accept` de los campos de archivo
EXIF_ORIENTATION = 0x0112
# Giro que pide la orientación de la cámara (la misma tabla que ImageOps.exif_transpose).
TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


ERRORS = {
    'too_big': _('La imagen es demasiado grande. Máximo: %(mb)s MB.'),
    'too_many_pixels': _('La imagen tiene demasiada resolución. Redúcela o súbela en JPG.'),
    'format': _('Usa una imagen JPG, PNG, WebP o GIF.'),
    'invalid': _('No se ha podido leer la imagen. Prueba con otra.'),
}


class ImageUploadError(ValueError):
    """La imagen no se puede usar. `code`: too_big, too_many_pixels, format o invalid."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code

    def as_validation_error(self) -> forms.ValidationError:
        """El error para el formulario, con el texto traducido."""
        return forms.ValidationError(ERRORS[self.code], code=self.code,
                                     params={'mb': MAX_UPLOAD_BYTES // (1024 * 1024)})


def reencode(upload, *, name: str, square: int | None = None, max_side: int | None = None,
             quality: int = 85) -> ContentFile:
    """La imagen subida, como WebP y sin metadatos.

    `square`: recorte centrado y cuadrado de ese lado (fotos de perfil). `max_side`: se reduce,
    sin recortar, hasta que ningún lado pase de esa medida (imágenes del mundo).
    """
    if upload.size > MAX_UPLOAD_BYTES:
        raise ImageUploadError('too_big')
    upload.seek(0)
    target = square or max_side
    try:
        with Image.open(upload) as image:
            if image.format not in ALLOWED_FORMATS:
                raise ImageUploadError('format')
            limit = MAX_PIXELS if image.format == 'JPEG' else MAX_PIXELS_OTHER
            if image.width * image.height > limit:
                raise ImageUploadError('too_many_pixels')
            orientation = image.getexif().get(EXIF_ORIENTATION)
            if image.format == 'JPEG' and target:
                image.draft('RGB', (target, target))        # descodifica ya reducida, sin bajar del tamaño final
            if image.mode not in ('RGB', 'RGBA', 'L', 'LA'):  # paleta, CMYK…: reducirlas así iría a lo bruto
                image = image.convert('RGBA')
            if square:
                # El recorte centrado y cuadrado es el mismo antes o después de girar: se gira ya pequeña.
                image = ImageOps.fit(image, (square, square), Image.Resampling.LANCZOS)
            elif max_side and max(image.size) > max_side:
                image = ImageOps.contain(image, (max_side, max_side), Image.Resampling.LANCZOS)
            if method := TRANSPOSE.get(orientation):
                image = image.transpose(method)              # respeta la orientación de la cámara
            out = BytesIO()
            image.convert('RGBA').save(out, 'WEBP', quality=quality, method=6)
    except ImageUploadError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        raise ImageUploadError('invalid') from error
    return ContentFile(out.getvalue(), name=name)
