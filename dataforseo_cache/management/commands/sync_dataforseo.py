"""Sincronización diaria de DataForSEO.

Renueva solo las peticiones vigiladas cuya respuesta venció, recoge las tareas
de cola estándar que ya estén listas y se detiene al llegar al tope del mes.
Pensada para una tarea programada diaria (cron, Coolify, Celery beat):

    python manage.py sync_dataforseo
"""

from django.core.management.base import BaseCommand, CommandError

from dataforseo_cache import client, conf, services


class Command(BaseCommand):
    help = "Renueva las peticiones vigiladas de DataForSEO que vencieron."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="Solo dice qué renovaría; no llama a la API."
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        if not conf.sync_enabled():
            self.stdout.write("La sincronización está apagada en la configuración del admin.")
            return
        credential = None if dry_run else self._credential()
        summary = services.sync_all(credential, dry_run=dry_run)
        for name, outcome in summary.items():
            self.stdout.write(f"{outcome}\t{name}")
        spend = services.spend_for()
        self.stdout.write(
            f"Gasto {spend.month:%Y-%m}: {spend.spent_usd:.4f} de {services.monthly_cap():.2f} USD, "
            f"{spend.calls} llamadas, {spend.cache_hits} lecturas de caché."
        )
        if "error" in summary.values():
            raise CommandError("Alguna petición vigilada falló; mira last_error en el admin.")

    def _credential(self):
        try:
            return conf.credential()
        except client.DataForSEOError as exc:
            raise CommandError(str(exc)) from None
