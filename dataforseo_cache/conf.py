"""Configuración de la app.

Se lee primero del admin (``DataForSEOConfig`` y ``TtlRule``); si un valor no
está ahí, de los ajustes de Django y, por último, del entorno. El entorno solo
sirve como arranque o respaldo.
"""

import os
from decimal import Decimal

from django.conf import settings

from . import client


def _get(name, default=None):
    value = getattr(settings, name, None)
    if value in (None, ""):
        value = os.environ.get(name, default)
    return value


def _config():
    from .models import DataForSEOConfig

    return DataForSEOConfig.current()


def credential() -> str:
    """``usuario:contraseña`` de la API: del admin, o DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD."""
    config = _config()
    if config is not None and config.login and config.has_password:
        return f"{config.login}:{config.reveal_password()}"
    login, password = _get("DATAFORSEO_LOGIN", ""), _get("DATAFORSEO_PASSWORD", "")
    if not login or not password:
        raise client.DataForSEOError(
            "Falta la credencial de DataForSEO: escríbela en el admin (Configuración)."
        )
    return f"{login}:{password}"


def monthly_cap() -> Decimal:
    config = _config()
    if config is not None:
        return Decimal(config.monthly_cap_usd)
    return Decimal(str(_get("DATAFORSEO_MONTHLY_CAP_USD", "10") or "10"))


def sync_enabled() -> bool:
    config = _config()
    return True if config is None else config.sync_enabled


def ttls() -> dict:
    from .models import TtlRule

    table = dict(client.DEFAULT_TTLS)
    table.update(getattr(settings, "DATAFORSEO_TTLS", None) or {})
    for rule in TtlRule.objects.all():
        prefix = "/" + rule.path_prefix.strip().strip("/") + "/"
        table[prefix] = rule.ttl_days * 24 * 3600
    return table


def allowed_prefixes() -> tuple:
    config = _config()
    if config is not None and config.allowed_prefixes.strip():
        return tuple(line.strip() for line in config.allowed_prefixes.splitlines() if line.strip())
    return tuple(getattr(settings, "DATAFORSEO_ALLOWED_PREFIXES", None) or client.DEFAULT_ALLOWED_PREFIXES)
