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

  Se cambian en el admin (Vigencias por ruta).
- **Historia**: las respuestas viejas no se borran; cada consulta pagada deja
  una fila nueva.
- **Peticiones vigiladas** (`WatchedRequest`, en el admin): las consultas fijas
  que la sincronización diaria mantiene al día, como las listas cerradas de
  keywords. Con `get_path` usan la cola estándar, más barata (SERP: 0,0006 USD
  por tarea frente a 0,002 en Live) y se recogen en la corrida siguiente.
- **Importar keywords de seguimiento** (CSV con `keyword`, `country` o
  `location_code`, `language`, y opcionales `target_url` y `group`): cada fila
  se vuelve una petición vigilada de posiciones en Google Organic, cola
  estándar, `depth` 100, renovada cada 14 días por defecto. Se carga desde el
  admin (**Peticiones vigiladas > Importar keywords (CSV)**, con **Solo
  revisar** para ver cambios y costo antes de guardar) o con
  `python manage.py import_keywords keywords.csv [--dry-run] [--ttl-days 14]
  [--depth 100] [--deactivate-missing]`. La carga no llama a la API. Costo:
  0,0006 USD por página de 10 resultados; 300 keywords con `depth` 100 cuestan
  hasta 1,80 USD por vuelta.
- **Tope mensual** (`MonthlySpend`): nada se paga cuando el gasto del mes llega
  a `DATAFORSEO_MONTHLY_CAP_USD`.
- **Sincronización diaria**, desde el admin:
  - Con Celery y django-celery-beat, la app crea al migrar la tarea periódica
    **DataForSEO: sincronización diaria** (todos los días a las 3:00, hora de
    `TIME_ZONE`). En **Periodic tasks** se cambia la hora, se pausa o se ejecuta.
  - La acción **Sincronizar ahora** de la Configuración la corre al momento, sin Celery.
  - La Configuración muestra la fecha y el resultado de la última sincronización.
  - Sin Celery: `python manage.py sync_dataforseo [--dry-run]` desde cron.
- **API opcional** (`dataforseo_cache.api.router`, django-ninja) para agentes:
  `POST /request`, `GET /cache`, `GET /cache/{id}`, `GET /budget`.
  `dataforseo_cache.capabilities` describe esas operaciones para catálogos de
  herramientas.

## Instalación

1. Añade la dependencia (`django-dataforseo-cache`) y `dataforseo_cache` a
   `INSTALLED_APPS`.
2. `python manage.py migrate`.
3. En el admin de Django, **DataForSEO (caché) > Configuración**: usuario y
   contraseña de la API (la contraseña se guarda cifrada y no se vuelve a
   mostrar), tope mensual, rutas permitidas para agentes y si la
   sincronización diaria está activa. En **Vigencias por ruta** se cambia la
   vigencia de cada tipo de dato, y en **Peticiones vigiladas** las consultas
   que se renuevan cada día.

   El entorno solo sirve de arranque o respaldo cuando el admin está vacío:

| Variable | Qué hace |
|---|---|
| `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` | Credencial si el admin no tiene una |
| `DATAFORSEO_MONTHLY_CAP_USD` | Tope si no hay configuración (10 por defecto) |
| `DATAFORSEO_CACHE_KEY` | Clave Fernet que cifra la contraseña; si falta, se deriva de `SECRET_KEY` (cambiar `SECRET_KEY` obliga a escribir la contraseña otra vez) |

4. Opcional, para agentes: monta el router en tu `NinjaAPI`
   (`api.add_router("/dataforseo/", router)`); usa la autenticación del anfitrión.
5. Con Celery beat no hace falta programar nada más; sin Celery, programa `python manage.py sync_dataforseo` una vez al día.

Rutas permitidas por la API: Labs, Keywords Data, SERP, AI Optimization,
Instant Pages, Lighthouse y `appendix/user_data`. Backlinks queda fuera
(exige suscripción aparte). Se cambian con `DATAFORSEO_ALLOWED_PREFIXES`.

## Términos de DataForSEO

Guardar las respuestas para uso propio está permitido. No se pueden revender ni
entregar en bruto a terceros: la app no expone la base tal cual fuera de la
autenticación del proyecto anfitrión.

## Dependencias

Django y `cryptography`. La API necesita `django-ninja` (extra `api`).
