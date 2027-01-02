"""Caché de DataForSEO: leer lo guardado antes de pagar, y el tope mensual.

Toda consulta a DataForSEO del proyecto pasa por ``fetch``: si hay una respuesta
vigente para la misma ruta y los mismos parámetros, la devuelve sin costo; si
no, revisa el tope del mes, llama a la API, guarda la respuesta y anota el
gasto.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from . import client, conf
from .models import CachedResponse, MonthlySpend, WatchedRequest

IN_QUEUE_CODES = ("40601", "40602")


class BudgetExceeded(client.DataForSEOError):
    """El gasto del mes ya llegó al tope."""


monthly_cap = conf.monthly_cap
ttls = conf.ttls


def _month(now):
    return timezone.localtime(now).date().replace(day=1)


def spend_for(now=None) -> MonthlySpend:
    now = now or timezone.now()
    spend, _ = MonthlySpend.objects.get_or_create(month=_month(now))
    return spend


def _add_spend(now, cost=Decimal("0"), calls=0, hits=0):
    spend = spend_for(now)
    MonthlySpend.objects.filter(pk=spend.pk).update(
        spent_usd=F("spent_usd") + cost, calls=F("calls") + calls, cache_hits=F("cache_hits") + hits
    )


def check_budget(now=None):
    spend = spend_for(now)
    cap = monthly_cap()
    if spend.spent_usd >= cap:
        raise BudgetExceeded(
            f"Tope de DataForSEO alcanzado: {spend.spent_usd:.2f} de {cap:.2f} USD este mes."
        )


def cached(path, params, now=None):
    """La respuesta vigente más reciente para esta petición, o None."""
    now = now or timezone.now()
    key = client.request_key(path, params)
    return (
        CachedResponse.objects.filter(key=key, expires_at__gt=now).order_by("-fetched_at").first()
    )


def store(path, params, response, cost, now, ttl_seconds=None, source=""):
    path = client.normalize_path(path)
    seconds = ttl_seconds if ttl_seconds is not None else client.ttl_for(path, ttls())
    return CachedResponse.objects.create(
        key=client.request_key(path, params),
        path=path,
        params=params,
        response=response,
        cost_usd=cost,
        fetched_at=now,
        expires_at=now + timedelta(seconds=seconds),
        source=source,
    )


def fetch(path, params, credential=conf.credential, *, force=False, ttl_seconds=None, source="", now=None, caller=None):
    """Devuelve ``(CachedResponse, desde_cache)``.

    ``credential`` es el texto ``usuario:contraseña`` o una función que lo da
    (así no se descifra si la respuesta ya está guardada).
    """
    now = now or timezone.now()
    path = client.normalize_path(path)
    params = params if params is not None else []
    if not force:
        entry = cached(path, params, now)
        if entry is not None:
            CachedResponse.objects.filter(pk=entry.pk).update(hits=F("hits") + 1, last_hit_at=now)
            _add_spend(now, hits=1)
            return entry, True
    check_budget(now)
    secret = credential() if callable(credential) else credential
    caller = caller or client.call
    try:
        payload = caller(secret, client.method_for(path), path, params)
    except client.DataForSEOError as exc:
        if exc.cost:
            _add_spend(now, cost=exc.cost, calls=1)
        raise
    cost = client.response_cost(payload)
    with transaction.atomic():
        entry = store(path, params, payload, cost, now, ttl_seconds, source)
        _add_spend(now, cost=cost, calls=1)
    return entry, False


def _watched_ttl(watched):
    return watched.ttl_days * 24 * 3600 if watched.ttl_days else None


def sync_watched(watched, credential, now=None, caller=None) -> str:
    """Pone al día una petición vigilada. Devuelve qué pasó, en una palabra."""
    now = now or timezone.now()
    caller = caller or client.call
    secret = credential() if callable(credential) else credential

    if watched.pending_task_id:
        get_path = watched.get_path.replace("{id}", watched.pending_task_id)
        try:
            payload = caller(secret, "GET", get_path, None)
        except client.DataForSEOError as exc:
            if any(code in str(exc) for code in IN_QUEUE_CODES):
                return "en_cola"
            raise
        store(
            watched.path, watched.params, payload, watched.pending_cost_usd, now,
            _watched_ttl(watched), source=f"vigilada:{watched.name}",
        )
        watched.pending_task_id, watched.pending_since, watched.pending_cost_usd = "", None, 0
        watched.last_synced_at, watched.last_error = now, ""
        watched.save()
        return "recogida"

    if cached(watched.path, watched.params, now) is not None:
        return "vigente"

    if watched.get_path:
        check_budget(now)
        payload = caller(secret, "POST", watched.path, watched.params)
        cost = client.response_cost(payload)
        _add_spend(now, cost=cost, calls=1)
        ids = client.task_ids(payload)
        if not ids:
            raise client.DataForSEOError("DataForSEO no devolvió el id de la tarea.")
        watched.pending_task_id, watched.pending_since, watched.pending_cost_usd = ids[0], now, cost
        watched.last_error = ""
        watched.save()
        return "encolada"

    fetch(
        watched.path, watched.params, secret, ttl_seconds=_watched_ttl(watched),
        source=f"vigilada:{watched.name}", now=now, caller=caller,
    )
    watched.last_synced_at, watched.last_error = now, ""
    watched.save()
    return "renovada"


def sync_all(credential=conf.credential, now=None, caller=None, dry_run=False) -> dict:
    """La sincronización diaria. Se detiene al llegar al tope del mes."""
    now = now or timezone.now()
    summary = {}
    if not conf.sync_enabled():
        return summary
    for watched in WatchedRequest.objects.filter(active=True):
        if dry_run:
            due = watched.pending_task_id or cached(watched.path, watched.params, now) is None
            outcome = "pendiente" if due else "vigente"
        else:
            try:
                outcome = sync_watched(watched, credential, now, caller)
            except BudgetExceeded:
                summary[watched.name] = "tope"
                break
            except client.DataForSEOError as exc:
                watched.last_error = str(exc)[:255]
                watched.save(update_fields=["last_error"])
                outcome = "error"
        summary[watched.name] = outcome
    return summary


def run_sync(now=None, caller=None, credential=conf.credential) -> str:
    """La sincronización diaria completa, con su resumen guardado en la configuración.

    La usan el comando ``sync_dataforseo``, la tarea de Celery y la acción del admin.
    """
    from .models import DataForSEOConfig

    now = now or timezone.now()
    config = DataForSEOConfig.current()
    if config is not None and not config.sync_enabled:
        return "La sincronización está apagada en la configuración."
    summary = sync_all(credential, now=now, caller=caller)
    spend = spend_for(now)
    lines = [f"{outcome}\t{name}" for name, outcome in summary.items()] or ["Sin peticiones vigiladas."]
    lines.append(
        f"Gasto {spend.month:%Y-%m}: {spend.spent_usd:.4f} de {monthly_cap():.2f} USD, "
        f"{spend.calls} llamadas, {spend.cache_hits} lecturas de caché."
    )
    text = "\n".join(lines)
    if config is not None:
        DataForSEOConfig.objects.filter(pk=config.pk).update(last_sync_at=now, last_sync_summary=text)
    return text
