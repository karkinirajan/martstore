from django import forms
from django.contrib import admin

from . import services
from .models import Payment


class ManualPaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["store", "plan", "period", "amount", "gateway_id"]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Read-only history. Adding a payment here records cash or a bank transfer as paid."""

    list_display = ("created_at", "store", "plan", "period", "amount", "gateway", "status")
    list_filter = ("status", "gateway")
    search_fields = ("store__name", "store__slug", "reference", "transaction_id", "gateway_id")
    form = ManualPaymentForm

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, payment, form, change):
        payment.gateway, payment.started_by = Payment.Gateway.MANUAL, request.user
        payment.save()
        services.confirm(payment, transaction_id=payment.gateway_id)
