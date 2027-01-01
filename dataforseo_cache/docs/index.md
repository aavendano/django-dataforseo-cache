# dataforseo_cache

Caché en Postgres de la API de DataForSEO. Cada consulta se paga una vez y se
lee gratis desde la base mientras siga vigente. Sirve a cualquier tienda o
proyecto Django: cada instalación tiene su base, su credencial y su tope.

## Qué ofrece

- **`services.fetch(path, tasks)`**: devuelve la respuesta vigente guardada para
  la misma ruta y los mismos parámetros, o llama a la API, la guarda y anota el
  costo. Antes de pagar revisa el tope del mes.
- **Vigencia por tipo de dato** (prefijo de ruta más largo):

| Ruta | Vigencia | Por qué |
|---|---|---|
| `/v3/keywords_data/` | 30 días | El volumen de Google Ads es un dato mensual |
| `/v3/dataforseo_labs/` | 7 días | Labs se actualiza cada semana |
| `keyword_overview`, `bulk_keyword_difficulty`, `competitors_domain`, `domain_intersection` | 30 días | Se usan cada mes o trimestre |
| `/v3/serp/` | 1 día | Una foto de posiciones por día |
| `/v3/ai_optimization/`, `/v3/on_page/` | 30 días | Medición mensual |

  Se cambian con el ajuste `DATAFORSEO_TTLS` (`{"/v3/serp/": 86400}`, en segundos).
- **Historia**: las respuestas viejas no se borran; cada consulta pagada deja
  una fila nueva.
- **Peticiones vigiladas** (`WatchedRequest`, en el admin): las consultas fijas
  que la sincronización diaria mantiene al día, como las listas cerradas de
  keywords. Con `get_path` usan la cola estándar, más barata (SERP: 0,0006 USD
  por tarea frente a 0,002 en Live) y se recogen en la corrida siguiente.
- **Tope mensual** (`MonthlySpend`): nada se paga cuando el gasto del mes llega
  a `DATAFORSEO_MONTHLY_CAP_USD`.
- **Comando** `python manage.py sync_dataforseo [--dry-run]`: renueva solo las
  vigiladas vencidas, recoge las tareas en cola y se detiene en el tope.
- **API opcional** (`dataforseo_cache.api.router`, django-ninja) para agentes:
  `POST /request`, `GET /cache`, `GET /cache/{id}`, `GET /budget`.
  `dataforseo_cache.capabilities` describe esas operaciones para catálogos de
  herramientas.

## Instalación

1. Añade la dependencia (`django-dataforseo-cache`) y `dataforseo_cache` a
   `INSTALLED_APPS`.
2. `python manage.py migrate`.
3. Variables de entorno:

| Variable | Por defecto | Qué hace |
|---|---|---|
| `DATAFORSEO_LOGIN` | — | Usuario de la API |
| `DATAFORSEO_PASSWORD` | — | Contraseña de la API |
| `DATAFORSEO_MONTHLY_CAP_USD` | `10` | Tope de gasto por mes |

4. Opcional, para agentes: monta el router en tu `NinjaAPI`
   (`api.add_router("/dataforseo/", router)`); usa la autenticación del anfitrión.
5. Programa `python manage.py sync_dataforseo` una vez al día.

Rutas permitidas por la API: Labs, Keywords Data, SERP, AI Optimization,
Instant Pages, Lighthouse y `appendix/user_data`. Backlinks queda fuera
(exige suscripción aparte). Se cambian con `DATAFORSEO_ALLOWED_PREFIXES`.

## Términos de DataForSEO

Guardar las respuestas para uso propio está permitido. No se pueden revender ni
entregar en bruto a terceros: la app no expone la base tal cual fuera de la
autenticación del proyecto anfitrión.

## Dependencias

Solo Django. La API necesita `django-ninja` (extra `api`).
