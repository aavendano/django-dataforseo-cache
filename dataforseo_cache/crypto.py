"""Cifrado de la contraseña de la API guardada en el admin (Fernet).

La clave sale de ``DATAFORSEO_CACHE_KEY`` (ajuste o entorno, una clave Fernet)
o, si no existe, se deriva de ``SECRET_KEY``. Si cambia la clave, la contraseña
guardada deja de leerse y hay que escribirla otra vez en el admin.
"""

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from .client import DataForSEOError


def _fernet() -> Fernet:
    key = getattr(settings, "DATAFORSEO_CACHE_KEY", None) or os.environ.get("DATAFORSEO_CACHE_KEY")
    if not key:
        digest = hashlib.sha256(("dataforseo_cache:" + settings.SECRET_KEY).encode()).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise DataForSEOError(
            "No se pudo descifrar la contraseña de DataForSEO; vuelve a escribirla en el admin."
        ) from None
