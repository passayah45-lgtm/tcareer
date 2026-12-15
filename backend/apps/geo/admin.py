
from django.contrib import admin
from django.db import transaction
from common.audit import AuditService
from .models import Market, Country, Currency, Language, CountrySettings, ExchangeRate


class ConfigurationAdmin(admin.ModelAdmin):
    # Do not copy free text, URLs, arbitrary JSON or provider configuration into the audit.
    def _state(self, obj):
        return {k: str(getattr(obj, k)) for k in (
            "is_active", "is_launch_market", "is_ui_language", "is_content_language",
            "rate", "vat_rate", "requires_age_verification", "minimum_age",
            "requires_gdpr", "data_residency_required",
        ) if hasattr(obj, k)}

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        before = self._state(self.model.objects.select_for_update().get(pk=obj.pk)) if change else None
        super().save_model(request, obj, form, change)
        AuditService.required(actor=request.user, target=obj, action="admin.configuration_saved",
                              source="Django model permission", previous=before, result=self._state(obj),
                              metadata={"fields": sorted(form.changed_data)})

    @transaction.atomic
    def delete_model(self, request, obj):
        current = self.model.objects.select_for_update().get(pk=obj.pk)
        AuditService.required(actor=request.user, target=current, action="admin.configuration_removed",
                              source="Django model permission", previous=self._state(current), result="deleted")
        super().delete_model(request, current)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset.select_for_update().order_by("pk"):
            self.delete_model(request, obj)


@admin.register(Market)
class MarketAdmin(ConfigurationAdmin):
    list_display = ["name", "code", "default_currency", "default_language", "is_active", "is_launch_market"]
    search_fields = ["name", "code"]
    list_filter = ["is_active", "is_launch_market"]


@admin.register(Country)
class CountryAdmin(ConfigurationAdmin):
    list_display = ["code", "name_en", "market", "default_currency", "default_language", "is_active"]
    search_fields = ["code", "name_en"]
    list_filter = ["is_active", "is_launch_market", "market"]


@admin.register(Currency)
class CurrencyAdmin(ConfigurationAdmin):
    list_display = ["code", "name", "symbol", "decimal_places", "is_active"]
    search_fields = ["code", "name"]


@admin.register(Language)
class LanguageAdmin(ConfigurationAdmin):
    list_display = ["code", "name_en", "name_local", "direction", "is_ui_language", "is_content_language"]
    search_fields = ["code", "name_en"]


@admin.register(CountrySettings)
class CountrySettingsAdmin(ConfigurationAdmin):
    list_display = ["country", "vat_rate", "tax_label", "default_payment_provider", "email_provider"]
    search_fields = ["country__name_en", "country__code"]


@admin.register(ExchangeRate)
class ExchangeRateAdmin(ConfigurationAdmin):
    list_display = ["from_currency", "to_currency", "rate", "source", "fetched_at"]
    list_filter = ["source"]
