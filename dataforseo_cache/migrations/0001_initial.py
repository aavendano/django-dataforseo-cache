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
        migrations.CreateModel(
            name="DataForSEOConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("login", models.CharField(blank=True, max_length=255, verbose_name="usuario de la API")),
                ("password_encrypted", models.TextField(blank=True, editable=False, verbose_name="contraseña (cifrada)")),
                ("monthly_cap_usd", models.DecimalField(decimal_places=2, default=10, max_digits=8, verbose_name="tope mensual (USD)")),
                (
                    "allowed_prefixes",
                    models.TextField(
                        blank=True,
                        help_text="Una por línea, por ejemplo /v3/dataforseo_labs/. Vacío: las de la app.",
                        verbose_name="rutas permitidas para agentes",
                    ),
                ),
                (
                    "sync_enabled",
                    models.BooleanField(
                        default=True,
                        help_text="Si está apagada, sync_dataforseo no consulta nada.",
                        verbose_name="sincronización diaria activa",
                    ),
                ),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="actualizado")),
            ],
            options={"verbose_name": "configuración", "verbose_name_plural": "configuración"},
        ),
        migrations.CreateModel(
            name="TtlRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "path_prefix",
                    models.CharField(help_text="Por ejemplo /v3/serp/", max_length=255, unique=True, verbose_name="prefijo de ruta"),
                ),
                ("ttl_days", models.PositiveIntegerField(verbose_name="vigencia (días)")),
                ("notes", models.CharField(blank=True, max_length=255, verbose_name="notas")),
            ],
            options={"verbose_name": "vigencia por ruta", "verbose_name_plural": "vigencias por ruta", "ordering": ["path_prefix"]},
        ),
    ]
