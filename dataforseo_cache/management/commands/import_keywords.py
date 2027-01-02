"""Carga un CSV de keywords como peticiones vigiladas de posiciones (SERP).

    python manage.py import_keywords keywords.csv --dry-run
    python manage.py import_keywords keywords.csv --ttl-days 14 --depth 100

El CSV lleva ``keyword``, ``country`` (o ``location_code``) y ``language``;
``target_url`` y ``group`` van a las notas. No llama a DataForSEO: la
sincronización diaria encola las tareas cuando toca.
"""

import sys

from django.core.management.base import BaseCommand, CommandError

from dataforseo_cache import keywords


class Command(BaseCommand):
    help = "Carga un CSV de keywords como peticiones vigiladas de posiciones en Google."

    def add_arguments(self, parser):
        parser.add_argument("csv", help="Ruta del CSV, o - para leerlo de la entrada estándar.")
        parser.add_argument("--prefix", default="serp", help="Prefijo del nombre de cada petición (serp).")
        parser.add_argument("--ttl-days", type=int, default=14, help="Cada cuántos días se renueva (14).")
        parser.add_argument("--depth", type=int, default=100, help="Resultados por búsqueda (100).")
        parser.add_argument(
            "--deactivate-missing", action="store_true",
            help="Desactiva las peticiones con el mismo prefijo que ya no están en el CSV.",
        )
        parser.add_argument("--dry-run", action="store_true", help="Solo dice qué haría.")

    def handle(self, *args, **options):
        path = options["csv"]
        try:
            if path == "-":
                text = sys.stdin.read()
            else:
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
        except OSError as exc:
            raise CommandError(f"No se pudo leer {path}: {exc}") from None
        try:
            result = keywords.import_keywords(
                text, prefix=options["prefix"], ttl_days=options["ttl_days"], depth=options["depth"],
                deactivate_missing=options["deactivate_missing"], dry_run=options["dry_run"],
            )
        except keywords.ImportErrorList as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(result.summary())
