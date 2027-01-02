"""Tarea de Celery para la sincronización diaria (solo si el proyecto usa Celery).

Con django-celery-beat instalado, la app crea al migrar la tarea periódica
"DataForSEO: sincronización diaria", que se programa, pausa o ejecuta desde el
admin (Periodic tasks).
"""

from . import services

TASK_NAME = "dataforseo_cache.tasks.sync_dataforseo"

try:
    from celery import shared_task
except ImportError:  # el proyecto no usa Celery: queda el comando sync_dataforseo
    shared_task = None

if shared_task is not None:

    @shared_task(name=TASK_NAME)
    def sync_dataforseo():
        return services.run_sync()
