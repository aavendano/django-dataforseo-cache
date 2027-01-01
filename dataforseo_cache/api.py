"""Router de django-ninja para agentes. Opcional: solo se importa si el anfitrión lo monta.

    from dataforseo_cache.api import router
    api.add_router("/dataforseo/", router, tags=["DataForSEO"])

La autenticación es la del ``NinjaAPI`` del anfitrión.
"""

from datetime import datetime
from typing import Any, Optional

from django.db.models import Q
from django.utils import timezone
from ninja import Router, Schema
from pydantic import Field

from . import client, conf, services
from .capabilities import CAPABILITIES
from .models import CachedResponse

router = Router()
_DOCS = {cap["operation_id"]: cap for cap in CAPABILITIES}


def _doc(operation_id):
    cap = _DOCS[operation_id]
    return {"summary": cap["summary"], "description": cap["when_to_use"], "operation_id": operation_id}


class RequestIn(Schema):
    path: str = Field(..., description="API path, e.g. /v3/dataforseo_labs/google/ranked_keywords/live")
    tasks: list[dict[str, Any]] = Field(default_factory=list, description="Task list as the API expects it.")
    refresh: bool = Field(False, description="Force a new paid query even if a valid answer is stored.")


class CachedResponseSummaryOut(Schema):
    id: int
    path: str
    params: Any
    cost_usd: float
    fetched_at: datetime
    expires_at: datetime
    valid: bool
    hits: int


class CachedResponseOut(CachedResponseSummaryOut):
    from_cache: bool = True
    response: Any


class BudgetOut(Schema):
    month: str
    spent_usd: float
    cap_usd: float
    paid_calls: int
    cache_hits: int


class ErrorOut(Schema):
    detail: str


def _summary(entry, now=None):
    now = now or timezone.now()
    return {
        "id": entry.pk,
        "path": entry.path,
        "params": entry.params,
        "cost_usd": float(entry.cost_usd),
        "fetched_at": entry.fetched_at,
        "expires_at": entry.expires_at,
        "valid": entry.expires_at > now,
        "hits": entry.hits,
    }


@router.post("/request", response={200: CachedResponseOut, 400: ErrorOut, 402: ErrorOut, 502: ErrorOut}, **_doc("dataforseo_request"))
def dataforseo_request(request, data: RequestIn):
    try:
        path = client.normalize_path(data.path)
    except client.DataForSEOError as exc:
        return 400, {"detail": str(exc)}
    if not client.is_allowed(path, conf.allowed_prefixes()):
        return 400, {"detail": f"Path not allowed: {path}. Allowed: {', '.join(conf.allowed_prefixes())}."}
    try:
        entry, from_cache = services.fetch(path, data.tasks, force=data.refresh, source="api")
    except services.BudgetExceeded as exc:
        return 402, {"detail": str(exc)}
    except client.DataForSEOError as exc:
        return 502, {"detail": str(exc)}
    return 200, {**_summary(entry), "from_cache": from_cache, "response": entry.response}


@router.get("/cache", response=list[CachedResponseSummaryOut], **_doc("list_dataforseo_cache"))
def list_dataforseo_cache(request, path: Optional[str] = None, text: Optional[str] = None, valid_only: bool = False, limit: int = 20):
    query = CachedResponse.objects.all()
    if path:
        query = query.filter(path__icontains=path)
    if text:
        query = query.filter(Q(params__icontains=text))
    now = timezone.now()
    if valid_only:
        query = query.filter(expires_at__gt=now)
    limit = max(1, min(limit, 100))
    return [_summary(entry, now) for entry in query.order_by("-fetched_at")[:limit]]


@router.get("/cache/{entry_id}", response={200: CachedResponseOut, 404: ErrorOut}, **_doc("get_dataforseo_cache_entry"))
def get_dataforseo_cache_entry(request, entry_id: int):
    entry = CachedResponse.objects.filter(pk=entry_id).first()
    if entry is None:
        return 404, {"detail": "Not found."}
    return 200, {**_summary(entry), "from_cache": True, "response": entry.response}


@router.get("/budget", response=BudgetOut, **_doc("get_dataforseo_budget"))
def get_dataforseo_budget(request):
    spend = services.spend_for()
    return {
        "month": spend.month.strftime("%Y-%m"),
        "spent_usd": float(spend.spent_usd),
        "cap_usd": float(conf.monthly_cap()),
        "paid_calls": spend.calls,
        "cache_hits": spend.cache_hits,
    }
