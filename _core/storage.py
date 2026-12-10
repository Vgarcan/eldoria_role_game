"""Almacenamiento de los estáticos en producción."""
from whitenoise.storage import CompressedManifestStaticFilesStorage


class EldoriaStaticStorage(CompressedManifestStaticFilesStorage):
    """El de WhiteNoise (con huella en el nombre y comprimido), pero reescribiendo también los
    `import ... from './x.js'` de los módulos JS con la huella de cada archivo. Sin esto, tras un
    despliegue el navegador podía mezclar un `main.js` nuevo con submódulos viejos de su caché (F5)."""

    support_js_module_import_aggregation = True
