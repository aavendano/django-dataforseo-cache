"""Cliente mínimo de la API de DataForSEO (sin Django).

No importa Django para que se pruebe solo. Autentica con el usuario y la
contraseña de la API (Basic) y devuelve el JSON tal cual. Sabe calcular la
huella de una petición (para la caché) y cuánto tiempo vale cada tipo de dato.
"""

import base64
import hashlib
import json
import urllib.error
import urllib.request
from decimal import Decimal

API_ROOT = "https://api.dataforseo.com"
TIMEOUT = 120
OK = 20000
DAY = 24 * 3600

# Cuánto vale una respuesta guardada, por prefijo de ruta (gana el más largo).
# Sale de la frecuencia con que DataForSEO renueva cada dato.
DEFAULT_TTLS = {
    "/v3/keywords_data/": 30 * DAY,  # volumen de Google Ads: dato mensual
    "/v3/dataforseo_labs/": 7 * DAY,  # Labs se actualiza cada semana
    "/v3/dataforseo_labs/google/keyword_overview/": 30 * DAY,
    "/v3/dataforseo_labs/google/bulk_keyword_difficulty/": 30 * DAY,
    "/v3/dataforseo_labs/google/competitors_domain/": 30 * DAY,
    "/v3/dataforseo_labs/google/domain_intersection/": 30 * DAY,
    "/v3/serp/": 1 * DAY,  # posiciones: una foto por día
    "/v3/ai_optimization/": 30 * DAY,
    "/v3/on_page/": 30 * DAY,
}
DEFAULT_TTL = 1 * DAY

# Rutas que el agente puede pedir. Backlinks y Business Data quedan fuera
# (Backlinks exige una suscripción aparte).
DEFAULT_ALLOWED_PREFIXES = (
    "/v3/dataforseo_labs/",
    "/v3/keywords_data/",
    "/v3/serp/",
    "/v3/ai_optimization/",
    "/v3/on_page/instant_pages",
    "/v3/on_page/lighthouse/",
    "/v3/appendix/user_data",
)


class DataForSEOError(Exception):
    """Error de red, de credencial o de la API. El mensaje no lleva secretos."""

    def __init__(self, message, cost=Decimal("0")):
        super().__init__(message)
        self.cost = cost


def normalize_path(path: str) -> str:
    path = "/" + str(path or "").strip().lstrip("/")
    if not path.startswith("/v3/"):
        raise DataForSEOError("La ruta debe empezar por /v3/.")
    if ".." in path or "?" in path or "#" in path:
        raise DataForSEOError("Ruta no válida.")
    return path.rstrip("/")


def request_key(path: str, payload) -> str:
    """Huella estable de una petición: misma ruta y mismos parámetros, misma clave."""
    canonical = json.dumps(
        {"path": normalize_path(path), "payload": payload},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def ttl_for(path: str, ttls: dict | None = None) -> int:
    """Segundos que vale la respuesta de esta ruta (prefijo más largo)."""
    table = ttls or DEFAULT_TTLS
    path = normalize_path(path) + "/"
    best, seconds = "", DEFAULT_TTL
    for prefix, value in table.items():
        if path.startswith(prefix) and len(prefix) > len(best):
            best, seconds = prefix, int(value)
    return seconds


def is_allowed(path: str, prefixes=DEFAULT_ALLOWED_PREFIXES) -> bool:
    path = normalize_path(path)
    return any(path.startswith(prefix.rstrip("/")) for prefix in prefixes)


def parse_credential(value: str) -> tuple[str, str]:
    """La credencial se guarda como ``usuario:contraseña`` de la API."""
    login, sep, password = str(value or "").partition(":")
    if not sep or not login.strip() or not password:
        raise DataForSEOError("La credencial de DataForSEO debe ser usuario:contraseña.")
    return login.strip(), password


def response_cost(payload: dict) -> Decimal:
    try:
        return Decimal(str(payload.get("cost") or 0))
    except Exception:  # noqa: BLE001 - un costo ilegible cuenta como cero
        return Decimal("0")


def check_response(payload: dict) -> dict:
    """Falla si la respuesta general o alguna tarea no salió bien."""
    cost = response_cost(payload)
    if payload.get("status_code") != OK:
        raise DataForSEOError(
            f"DataForSEO respondió {payload.get('status_code')}: {payload.get('status_message')}", cost
        )
    for task in payload.get("tasks") or []:
        code = task.get("status_code")
        # 20100 = tarea creada (cola estándar); 20000 = resultado listo.
        if code not in (OK, 20100):
            raise DataForSEOError(f"Tarea con error {code}: {task.get('status_message')}", cost)
    return payload


def call(credential: str, method: str, path: str, payload=None, opener=urllib.request.urlopen) -> dict:
    """Llama a la API y devuelve el JSON. ``payload`` es la lista de tareas."""
    login, password = parse_credential(credential)
    token = base64.b64encode(f"{login}:{password}".encode()).decode()
    data = None if method == "GET" else json.dumps(payload if payload is not None else []).encode()
    request = urllib.request.Request(
        API_ROOT + normalize_path(path),
        data=data,
        method=method,
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
    )
    try:
        with opener(request, timeout=TIMEOUT) as response:
            body = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        raise DataForSEOError(f"DataForSEO respondió HTTP {exc.code}: {exc.reason}") from None
    except urllib.error.URLError as exc:
        raise DataForSEOError(f"No se pudo conectar con DataForSEO: {exc.reason}") from None
    except json.JSONDecodeError:
        raise DataForSEOError("DataForSEO devolvió una respuesta que no es JSON.") from None
    return check_response(body)


GET_SUFFIXES = ("/tasks_ready", "/user_data", "/locations", "/languages", "/status", "/id_list")


def method_for(path: str) -> str:
    """GET para leer tareas y listas gratuitas; POST para el resto."""
    path = normalize_path(path)
    if "/task_get/" in path or path.endswith(GET_SUFFIXES):
        return "GET"
    return "POST"


def task_ids(payload: dict) -> list[str]:
    return [task["id"] for task in payload.get("tasks") or [] if task.get("id")]
