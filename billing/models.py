import uuid

from django.conf import settings
from django.db import models

from stores.models import Plan, Store


class Payment(models.Model):
    """One attempt to pay for a plan. Each try gets its own reference; gateways refuse repeats."""

    class Period(models.TextChoices):
        MONTH = "month", "1 month"
        YEAR = "year", "1 year"

    class Gateway(models.TextChoices):
        ESEWA = "esewa", "eSewa"
        KHALTI = "khalti", "Khalti"
        MANUAL = "manual", "Recorded by MartSummit"

    class Status(models.TextChoices):
        STARTED = "started", "Waiting for payment"
        PAID = "paid", "Paid"
        FAILED = "failed", "Not completed"

    reference = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="payments")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    period = models.CharField(max_length=5, choices=Period)
    amount = models.PositiveIntegerField("amount in NPR")
    gateway = models.CharField(max_length=6, choices=Gateway)
    status = models.CharField(max_length=7, choices=Status, default=Status.STARTED)
    gateway_id = models.CharField(
        max_length=80, blank=True, help_text="Khalti's payment id, or a bank or receipt number."
    )
    transaction_id = models.CharField(max_length=80, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    covers_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["status", "created_at"], name="payment_open_idx")]

    def __str__(self):
        return f"{self.store}: {self.plan}, {self.get_period_display()}"
