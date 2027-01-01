from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CachedResponse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(db_index=True, max_length=64, verbose_name="huella")),
                ("path", models.CharField(db_index=True, max_length=255, verbose_name="ruta")),
                ("params", models.JSONField(blank=True, default=list, verbose_name="parámetros")),
                ("response", models.JSONField(blank=True, default=dict, verbose_name="respuesta")),
                ("cost_usd", models.DecimalField(decimal_places=6, default=0, max_digits=10, verbose_name="costo (USD)")),
                ("fetched_at", models.DateTimeField(db_index=True, verbose_name="consultado")),
                ("expires_at", models.DateTimeField(db_index=True, verbose_name="vence")),
                ("hits", models.PositiveIntegerField(default=0, verbose_name="lecturas desde la caché")),
                ("last_hit_at", models.DateTimeField(blank=True, null=True, verbose_name="última lectura")),
                ("source", models.CharField(blank=True, max_length=40, verbose_name="origen")),
            ],
            options={
                "verbose_name": "respuesta guardada",
                "verbose_name_plural": "respuestas guardadas",
                "ordering": ["-fetched_at"],
                "indexes": [models.Index(fields=["key", "-fetched_at"], name="dataforseo_key_fetched")],
            },
        ),
        migrations.CreateModel(
            name="MonthlySpend",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("month", models.DateField(help_text="Primer día del mes.", unique=True, verbose_name="mes")),
                ("spent_usd", models.DecimalField(decimal_places=6, default=0, max_digits=10, verbose_name="gastado (USD)")),
                ("calls", models.PositiveIntegerField(default=0, verbose_name="llamadas pagadas")),
                ("cache_hits", models.PositiveIntegerField(default=0, verbose_name="lecturas de caché")),
            ],
            options={
                "verbose_name": "gasto mensual",
                "verbose_name_plural": "gasto mensual",
                "ordering": ["-month"],
            },
        ),
        migrations.CreateModel(
            name="WatchedRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True, verbose_name="nombre")),
                ("path", models.CharField(max_length=255, verbose_name="ruta")),
                ("params", models.JSONField(default=list, verbose_name="parámetros")),
                (
                    "get_path",
                    models.CharField(
                        blank=True,
                        help_text="Solo cola estándar, por ejemplo /v3/serp/google/organic/task_get/advanced/{id}",
                        max_length=255,
                        verbose_name="ruta para recoger",
                    ),
                ),
                (
                    "ttl_days",
                    models.PositiveIntegerField(
                        blank=True, help_text="Vacío: la de la ruta.", null=True, verbose_name="vigencia (días)"
                    ),
                ),
                ("active", models.BooleanField(default=True, verbose_name="activa")),
                ("notes", models.TextField(blank=True, verbose_name="notas")),
                ("pending_task_id", models.CharField(blank=True, max_length=80, verbose_name="tarea en cola")),
                ("pending_since", models.DateTimeField(blank=True, null=True, verbose_name="en cola desde")),
                ("pending_cost_usd", models.DecimalField(decimal_places=6, default=0, max_digits=10)),
                ("last_synced_at", models.DateTimeField(blank=True, null=True, verbose_name="última sincronización")),
                ("last_error", models.CharField(blank=True, max_length=255, verbose_name="último error")),
            ],
            options={
                "verbose_name": "petición vigilada",
                "verbose_name_plural": "peticiones vigiladas",
                "ordering": ["name"],
            },
        ),
    ]
