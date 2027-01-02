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
        if not conf.sync_enabled():
            self.stdout.write("La sincronización está apagada en la configuración del admin.")
            return
        if options["dry_run"]:
            for name, outcome in services.sync_all(None, dry_run=True).items():
                self.stdout.write(f"{outcome}\t{name}")
            return
        try:
            text = services.run_sync()
        except client.DataForSEOError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(text)
        if "error\t" in text:
            raise CommandError("Alguna petición vigilada falló; mira last_error en el admin.")
