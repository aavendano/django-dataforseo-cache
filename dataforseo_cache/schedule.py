"""Tarea periódica por defecto en django-celery-beat, editable después en el admin."""

from zoneinfo import ZoneInfo

from django.apps import apps
from django.conf import settings

from .tasks import TASK_NAME, shared_task

PERIODIC_TASK_NAME = "DataForSEO: sincronización diaria"


def ensure_periodic_task(**kwargs) -> bool:
    """Crea la tarea (todos los días a las 3:00, hora del proyecto) si no existe.

    No toca una tarea que ya exista, así que los cambios hechos en el admin se
    conservan. Devuelve True si la creó.
    """
    if shared_task is None or not apps.is_installed("django_celery_beat"):
        return False
    from django_celery_beat.models import CrontabSchedule, PeriodicTask

    if PeriodicTask.objects.filter(name=PERIODIC_TASK_NAME).exists():
        return False
    crontab, _ = CrontabSchedule.objects.get_or_create(
        minute="0",
        hour="3",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone=ZoneInfo(settings.TIME_ZONE),
    )
    PeriodicTask.objects.create(
        name=PERIODIC_TASK_NAME,
        task=TASK_NAME,
        crontab=crontab,
        enabled=True,
        description="Renueva las peticiones vigiladas vencidas de DataForSEO. Se detiene en el tope mensual.",
    )
    return True
