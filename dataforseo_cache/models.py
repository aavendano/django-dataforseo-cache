from django.db import models


class CachedResponse(models.Model):
    """Una respuesta de DataForSEO guardada. Cada consulta pagada deja una fila.

    Las filas viejas no se borran: son la historia (por ejemplo, posiciones por
    fecha). La vigente para una petición es la más reciente con ``expires_at``
    en el futuro.
    """

    key = models.CharField("huella", max_length=64, db_index=True)
    path = models.CharField("ruta", max_length=255, db_index=True)
    params = models.JSONField("parámetros", default=list, blank=True)
    response = models.JSONField("respuesta", default=dict, blank=True)
    cost_usd = models.DecimalField("costo (USD)", max_digits=10, decimal_places=6, default=0)
    fetched_at = models.DateTimeField("consultado", db_index=True)
    expires_at = models.DateTimeField("vence", db_index=True)
    hits = models.PositiveIntegerField("lecturas desde la caché", default=0)
    last_hit_at = models.DateTimeField("última lectura", null=True, blank=True)
    source = models.CharField("origen", max_length=40, blank=True)

    class Meta:
        ordering = ["-fetched_at"]
        verbose_name = "respuesta guardada"
        verbose_name_plural = "respuestas guardadas"
        indexes = [models.Index(fields=["key", "-fetched_at"], name="dataforseo_key_fetched")]

    def __str__(self):
        return f"{self.path} · {self.fetched_at:%Y-%m-%d %H:%M}"


class WatchedRequest(models.Model):
    """Una petición fija que la sincronización diaria mantiene al día.

    Es la forma genérica de las listas cerradas: por ejemplo el volumen de las
    keywords de seguimiento o sus posiciones. Si ``path`` es un ``task_post``
    (cola estándar, más barata), ``get_path`` dice dónde recoger el resultado,
    con ``{id}`` en el lugar del id de la tarea.
    """

    name = models.CharField("nombre", max_length=120, unique=True)
    path = models.CharField("ruta", max_length=255)
    params = models.JSONField("parámetros", default=list)
    get_path = models.CharField(
        "ruta para recoger",
        max_length=255,
        blank=True,
        help_text="Solo cola estándar, por ejemplo /v3/serp/google/organic/task_get/advanced/{id}",
    )
    ttl_days = models.PositiveIntegerField(
        "vigencia (días)", null=True, blank=True, help_text="Vacío: la de la ruta."
    )
    active = models.BooleanField("activa", default=True)
    notes = models.TextField("notas", blank=True)
    pending_task_id = models.CharField("tarea en cola", max_length=80, blank=True)
    pending_since = models.DateTimeField("en cola desde", null=True, blank=True)
    pending_cost_usd = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    last_synced_at = models.DateTimeField("última sincronización", null=True, blank=True)
    last_error = models.CharField("último error", max_length=255, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "petición vigilada"
        verbose_name_plural = "peticiones vigiladas"

    def __str__(self):
        return self.name


class MonthlySpend(models.Model):
    """Gasto de DataForSEO por mes, para no pasar el tope."""

    month = models.DateField("mes", unique=True, help_text="Primer día del mes.")
    spent_usd = models.DecimalField("gastado (USD)", max_digits=10, decimal_places=6, default=0)
    calls = models.PositiveIntegerField("llamadas pagadas", default=0)
    cache_hits = models.PositiveIntegerField("lecturas de caché", default=0)

    class Meta:
        ordering = ["-month"]
        verbose_name = "gasto mensual"
        verbose_name_plural = "gasto mensual"

    def __str__(self):
        return f"{self.month:%Y-%m}: {self.spent_usd} USD"


class DataForSEOConfig(models.Model):
    """Configuración de la instalación, editable en el admin. Una sola fila."""

    login = models.CharField("usuario de la API", max_length=255, blank=True)
    password_encrypted = models.TextField("contraseña (cifrada)", blank=True, editable=False)
    monthly_cap_usd = models.DecimalField("tope mensual (USD)", max_digits=8, decimal_places=2, default=10)
    allowed_prefixes = models.TextField(
        "rutas permitidas para agentes",
        blank=True,
        help_text="Una por línea, por ejemplo /v3/dataforseo_labs/. Vacío: las de la app.",
    )
    sync_enabled = models.BooleanField(
        "sincronización diaria activa", default=True,
        help_text="Si está apagada, sync_dataforseo no consulta nada.",
    )
    last_sync_at = models.DateTimeField("última sincronización", null=True, blank=True)
    last_sync_summary = models.TextField("resultado de la última sincronización", blank=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "configuración"
        verbose_name_plural = "configuración"

    def __str__(self):
        return "Configuración de DataForSEO"

    @property
    def has_password(self):
        return bool(self.password_encrypted)

    def set_password(self, value: str) -> None:
        from . import crypto

        self.password_encrypted = crypto.encrypt(value) if value else ""

    def reveal_password(self) -> str:
        from . import crypto

        return crypto.decrypt(self.password_encrypted) if self.password_encrypted else ""

    @classmethod
    def current(cls):
        return cls.objects.order_by("pk").first()


class TtlRule(models.Model):
    """Vigencia de las respuestas por prefijo de ruta; reemplaza la de la app."""

    path_prefix = models.CharField("prefijo de ruta", max_length=255, unique=True, help_text="Por ejemplo /v3/serp/")
    ttl_days = models.PositiveIntegerField("vigencia (días)")
    notes = models.CharField("notas", max_length=255, blank=True)

    class Meta:
        ordering = ["path_prefix"]
        verbose_name = "vigencia por ruta"
        verbose_name_plural = "vigencias por ruta"

    def __str__(self):
        return f"{self.path_prefix}: {self.ttl_days} días"
