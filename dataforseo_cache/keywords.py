"""Carga una lista de keywords como peticiones vigiladas de posiciones (SERP).

La lista es un CSV con las columnas ``keyword``, ``country`` (o
``location_code``) y ``language``; ``target_url`` y ``group`` son opcionales y
quedan en las notas. Cada fila se vuelve una ``WatchedRequest`` de la cola
estándar de Google Organic, que la sincronización diaria renueva solo cuando
vence su vigencia.

La usan el comando ``import_keywords`` y el formulario del admin.
"""

import csv
import io
import math
from dataclasses import dataclass, field
from decimal import Decimal

from .models import WatchedRequest

SERP_POST = "/v3/serp/google/organic/task_post"
SERP_GET = "/v3/serp/google/organic/task_get/regular/{id}"
# Precio de la cola estándar por página de 10 resultados (enero de 2027).
PAGE_PRICE_USD = Decimal("0.0006")

# Códigos de ubicación de DataForSEO por país (ISO 3166-1 alfa-2).
LOCATIONS = {
    "AU": 2036, "BR": 2076, "CA": 2124, "CL": 2152, "CO": 2170, "DE": 2276, "ES": 2724,
    "FR": 2250, "GB": 2826, "IE": 2372, "IT": 2380, "MX": 2484, "NZ": 2554, "PE": 2604,
    "US": 2840,
}
REQUIRED = ("keyword", "language")
NAME_MAX = 120


class ImportErrorList(ValueError):
    """El CSV tiene filas que no se pueden cargar."""


@dataclass
class ImportResult:
    created: list = field(default_factory=list)
    updated: list = field(default_factory=list)
    unchanged: list = field(default_factory=list)
    deactivated: list = field(default_factory=list)
    active_total: int = 0
    cost_per_run_usd: Decimal = Decimal("0")
    cost_per_month_usd: Decimal = Decimal("0")
    dry_run: bool = False

    def summary(self) -> str:
        verb = "Se crearían" if self.dry_run else "Creadas"
        return (
            f"{verb} {len(self.created)}, actualizadas {len(self.updated)}, "
            f"sin cambios {len(self.unchanged)}, desactivadas {len(self.deactivated)}. "
            f"{self.active_total} activas con este prefijo: hasta {self.cost_per_run_usd:.2f} USD "
            f"por vuelta y unos {self.cost_per_month_usd:.2f} USD al mes."
        )


def read_rows(text: str) -> list[dict]:
    """Lee el CSV y valida cada fila. Falla con todas las filas malas a la vez."""
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [h for h in REQUIRED if h not in header]
    if "country" not in header and "location_code" not in header:
        missing.append("country o location_code")
    if missing:
        raise ImportErrorList(f"Faltan columnas: {', '.join(missing)}.")
    rows, errors, seen = [], [], set()
    for number, raw in enumerate(reader, start=2):
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        keyword = " ".join(row.get("keyword", "").lower().split())
        language = row.get("language", "").lower()
        country = row.get("country", "").upper()
        location = row.get("location_code", "")
        if not keyword:
            continue
        if location:
            if not location.isdigit():
                errors.append(f"fila {number}: location_code no es un número")
                continue
            location_code = int(location)
        elif country in LOCATIONS:
            location_code = LOCATIONS[country]
        else:
            errors.append(f"fila {number}: país desconocido «{country}»; usa location_code")
            continue
        if not language:
            errors.append(f"fila {number}: falta el idioma")
            continue
        ident = (location_code, language, keyword)
        if ident in seen:
            continue
        seen.add(ident)
        rows.append({
            "keyword": keyword, "language": language, "location_code": location_code,
            "label": country or str(location_code),
            "target_url": row.get("target_url", ""), "group": row.get("group", ""),
        })
    if errors:
        raise ImportErrorList("; ".join(errors[:20]) + ("…" if len(errors) > 20 else ""))
    return rows


def request_name(prefix: str, row: dict) -> str:
    return f"{prefix} {row['label']} {row['language']}: {row['keyword']}"[:NAME_MAX]


def request_params(row: dict, depth: int) -> list:
    return [{
        "keyword": row["keyword"],
        "location_code": row["location_code"],
        "language_code": row["language"],
        "depth": depth,
        "resolve_poisoned_results": False,
    }]


def request_notes(row: dict) -> str:
    lines = []
    if row["group"]:
        lines.append(f"grupo: {row['group']}")
    if row["target_url"]:
        lines.append(f"url objetivo: {row['target_url']}")
    return "\n".join(lines)


def estimate(count: int, depth: int, ttl_days: int) -> tuple[Decimal, Decimal]:
    per_run = PAGE_PRICE_USD * count * math.ceil(depth / 10)
    per_month = per_run * Decimal(30) / Decimal(max(ttl_days, 1))
    return per_run.quantize(Decimal("0.01")), per_month.quantize(Decimal("0.01"))


def import_keywords(
    text: str, *, prefix: str = "serp", ttl_days: int = 14, depth: int = 100,
    deactivate_missing: bool = False, dry_run: bool = False,
) -> ImportResult:
    if not 10 <= depth <= 700:
        raise ImportErrorList("depth debe estar entre 10 y 700.")
    if ttl_days < 1:
        raise ImportErrorList("La vigencia debe ser de al menos 1 día.")
    prefix = prefix.strip() or "serp"
    rows = read_rows(text)
    result = ImportResult(dry_run=dry_run)
    existing = {w.name: w for w in WatchedRequest.objects.filter(name__startswith=f"{prefix} ")}
    wanted = set()
    for row in rows:
        name = request_name(prefix, row)
        wanted.add(name)
        values = {
            "path": SERP_POST, "get_path": SERP_GET, "params": request_params(row, depth),
            "ttl_days": ttl_days, "notes": request_notes(row), "active": True,
        }
        current = existing.get(name)
        if current is None:
            result.created.append(name)
            if not dry_run:
                WatchedRequest.objects.create(name=name, **values)
            continue
        changed = [k for k, v in values.items() if getattr(current, k) != v]
        if not changed:
            result.unchanged.append(name)
            continue
        result.updated.append(name)
        if not dry_run:
            for k in changed:
                setattr(current, k, values[k])
            current.save(update_fields=changed)
    if deactivate_missing:
        for name, watched in existing.items():
            if name not in wanted and watched.active:
                result.deactivated.append(name)
                if not dry_run:
                    WatchedRequest.objects.filter(pk=watched.pk).update(active=False)
    if dry_run:
        kept = {n for n, w in existing.items() if w.active and n not in result.deactivated}
        result.active_total = len(wanted | kept)
    else:
        result.active_total = WatchedRequest.objects.filter(name__startswith=f"{prefix} ", active=True).count()
    result.cost_per_run_usd, result.cost_per_month_usd = estimate(result.active_total, depth, ttl_days)
    return result
