from django.apps import AppConfig
from django.db.models.signals import post_migrate


class DataForSEOCacheConfig(AppConfig):
    name = "dataforseo_cache"
    label = "dataforseo_cache"
    verbose_name = "DataForSEO (caché)"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from .schedule import ensure_periodic_task

        post_migrate.connect(ensure_periodic_task, sender=self, dispatch_uid="dataforseo_cache_periodic_task")
