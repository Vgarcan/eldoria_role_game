from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Usuario propio del proyecto (AUTH_USER_MODEL).

    Se define antes de la primera migración para poder ampliarlo sin
    migraciones difíciles. El email es único porque es el identificador de
    acceso con allauth.
    """

    email = models.EmailField('correo electrónico', unique=True)
