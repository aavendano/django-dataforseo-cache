from django.contrib import admin

from .models import CachedResponse, MonthlySpend, WatchedRequest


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
