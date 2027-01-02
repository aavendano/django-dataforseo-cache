from django import forms
from django.contrib import admin, messages

from .models import CachedResponse, DataForSEOConfig, MonthlySpend, TtlRule, WatchedRequest


class DataForSEOConfigForm(forms.ModelForm):
    password = forms.CharField(
        label="Contraseña de la API",
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
        help_text="Se guarda cifrada y no se vuelve a mostrar. Déjala vacía para conservar la actual.",
    )
    clear_password = forms.BooleanField(label="Borrar la contraseña guardada", required=False)

    class Meta:
        model = DataForSEOConfig
        fields = ("login", "monthly_cap_usd", "allowed_prefixes", "sync_enabled")

    def save(self, commit=True):
        config = super().save(commit=False)
        if self.cleaned_data.get("clear_password"):
            config.set_password("")
        elif self.cleaned_data.get("password"):
            config.set_password(self.cleaned_data["password"])
        if commit:
            config.save()
        return config


@admin.register(DataForSEOConfig)
class DataForSEOConfigAdmin(admin.ModelAdmin):
    form = DataForSEOConfigForm
    list_display = ("__str__", "login", "has_password", "monthly_cap_usd", "sync_enabled", "updated_at")
    readonly_fields = ("last_sync_at", "last_sync_summary", "updated_at")
    fields = (
        "login", "password", "clear_password", "monthly_cap_usd", "allowed_prefixes", "sync_enabled",
        "last_sync_at", "last_sync_summary", "updated_at",
    )
    actions = ["sync_now"]

    @admin.action(description="Sincronizar ahora")
    def sync_now(self, request, queryset):
        from . import client, services

        try:
            summary = services.run_sync()
        except client.DataForSEOError as exc:
            self.message_user(request, f"No se pudo sincronizar: {exc}", messages.ERROR)
            return
        self.message_user(request, summary.replace("\t", " "), messages.SUCCESS)

    @admin.display(boolean=True, description="contraseña guardada")
    def has_password(self, obj):
        return obj.has_password

    def has_add_permission(self, request):
        return not DataForSEOConfig.objects.exists()


@admin.register(TtlRule)
class TtlRuleAdmin(admin.ModelAdmin):
    list_display = ("path_prefix", "ttl_days", "notes")
    search_fields = ("path_prefix", "notes")


@admin.register(CachedResponse)
class CachedResponseAdmin(admin.ModelAdmin):
    """Respuestas guardadas. Solo lectura: las crea la caché al consultar."""

    list_display = ("fetched_at", "path", "cost_usd", "expires_at", "hits", "source")
    list_filter = ("path", "source")
    search_fields = ("path", "key")
    date_hierarchy = "fetched_at"
    readonly_fields = (
        "key", "path", "params", "response", "cost_usd", "fetched_at", "expires_at",
        "hits", "last_hit_at", "source",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(WatchedRequest)
class WatchedRequestAdmin(admin.ModelAdmin):
    list_display = ("name", "path", "active", "ttl_days", "last_synced_at", "pending_task_id", "last_error")
    list_filter = ("active", "path")
    search_fields = ("name", "path", "notes")
    readonly_fields = ("pending_task_id", "pending_since", "pending_cost_usd", "last_synced_at", "last_error")


@admin.register(MonthlySpend)
class MonthlySpendAdmin(admin.ModelAdmin):
    list_display = ("month", "spent_usd", "calls", "cache_hits")
    readonly_fields = ("month", "spent_usd", "calls", "cache_hits")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
