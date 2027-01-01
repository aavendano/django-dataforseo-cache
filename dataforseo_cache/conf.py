"""Ajustes de la app. Cada uno se lee de settings y, si falta, del entorno."""

import os
from decimal import Decimal

from django.conf import settings

from . import client


def _get(name, default=None):
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return value


def credential() -> str:
    """``usuario:contraseña`` de la API (DATAFORSEO_LOGIN y DATAFORSEO_PASSWORD)."""
    login, password = _get("DATAFORSEO_LOGIN", ""), _get("DATAFORSEO_PASSWORD", "")
    if not login or not password:
        raise client.DataForSEOError("Faltan DATAFORSEO_LOGIN y DATAFORSEO_PASSWORD.")
    return f"{login}:{password}"


def monthly_cap() -> Decimal:
    return Decimal(str(_get("DATAFORSEO_MONTHLY_CAP_USD", "10") or "10"))


def ttls() -> dict:
    table = dict(client.DEFAULT_TTLS)
    table.update(getattr(settings, "DATAFORSEO_TTLS", None) or {})
    return table


def allowed_prefixes() -> tuple:
    return tuple(getattr(settings, "DATAFORSEO_ALLOWED_PREFIXES", None) or client.DEFAULT_ALLOWED_PREFIXES)
