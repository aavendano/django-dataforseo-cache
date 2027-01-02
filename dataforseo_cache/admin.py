from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path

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


class ImportKeywordsForm(forms.Form):
    csv_file = forms.FileField(
        label="CSV de keywords",
        help_text="Columnas keyword, country (o location_code) y language; target_url y group son opcionales.",
    )
    prefix = forms.CharField(label="Prefijo del nombre", initial="serp", max_length=40)
    ttl_days = forms.IntegerField(label="Renovar cada (días)", initial=14, min_value=1)
    depth = forms.IntegerField(label="Resultados por búsqueda", initial=100, min_value=10, max_value=700)
    deactivate_missing = forms.BooleanField(
        label="Desactivar las que ya no estén en el CSV", required=False,
    )
    dry_run = forms.BooleanField(
        label="Solo revisar", required=False, initial=True,
        help_text="Muestra qué cambiaría y el costo estimado sin guardar nada.",
    )


@admin.register(WatchedRequest)
class WatchedRequestAdmin(admin.ModelAdmin):
    list_display = ("name", "path", "active", "ttl_days", "last_synced_at", "pending_task_id", "last_error")
    list_filter = ("active", "path")
    search_fields = ("name", "path", "notes")
    readonly_fields = ("pending_task_id", "pending_since", "pending_cost_usd", "last_synced_at", "last_error")
    change_list_template = "admin/dataforseo_cache/watchedrequest/change_list.html"
    actions = ["activate", "deactivate"]

    def get_urls(self):
        extra = [
            path(
                "import-keywords/",
                self.admin_site.admin_view(self.import_keywords_view),
                name="dataforseo_cache_watchedrequest_import_keywords",
            )
        ]
        return extra + super().get_urls()

    def import_keywords_view(self, request):
        from . import keywords

        if not self.has_add_permission(request):
            self.message_user(request, "No tienes permiso para crear peticiones vigiladas.", messages.ERROR)
            return redirect("admin:dataforseo_cache_watchedrequest_changelist")
        result = None
        form = ImportKeywordsForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            try:
                text = data["csv_file"].read().decode("utf-8-sig")
                result = keywords.import_keywords(
                    text, prefix=data["prefix"], ttl_days=data["ttl_days"], depth=data["depth"],
                    deactivate_missing=data["deactivate_missing"], dry_run=data["dry_run"],
                )
            except UnicodeDecodeError:
                form.add_error("csv_file", "El archivo debe estar en UTF-8.")
            except keywords.ImportErrorList as exc:
                form.add_error("csv_file", str(exc))
            else:
                if not data["dry_run"]:
                    self.message_user(request, result.summary(), messages.SUCCESS)
                    return redirect("admin:dataforseo_cache_watchedrequest_changelist")
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Importar keywords de seguimiento",
            "form": form,
            "result": result,
        }
        return TemplateResponse(request, "admin/dataforseo_cache/watchedrequest/import_keywords.html", context)

    @admin.action(description="Activar")
    def activate(self, request, queryset):
        self.message_user(request, f"{queryset.update(active=True)} activadas.", messages.SUCCESS)

    @admin.action(description="Desactivar")
    def deactivate(self, request, queryset):
        self.message_user(request, f"{queryset.update(active=False)} desactivadas.", messages.SUCCESS)


@admin.register(MonthlySpend)
class MonthlySpendAdmin(admin.ModelAdmin):
    list_display = ("month", "spent_usd", "calls", "cache_hits")
    readonly_fields = ("month", "spent_usd", "calls", "cache_hits")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
