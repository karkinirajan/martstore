from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string

from stores.scoping import StoreOwned

# No 0/O or 1/I, so an order number can be read out over the phone.
NUMBER_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def new_order_number():
    return "MS" + get_random_string(8, NUMBER_ALPHABET)


class Branch(StoreOwned):
    name = models.CharField(max_length=80)
    address = models.CharField(max_length=160)
    city = models.CharField(max_length=60)
    hours = models.CharField(max_length=80)
    phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "name"]
        verbose_name_plural = "branches"
        constraints = [
            models.UniqueConstraint(fields=["store", "name"], name="branch_name_per_store")
        ]

    def __str__(self):
        return f"{self.name}, {self.city}"


class DeliveryArea(StoreOwned):
    name = models.CharField(max_length=80)
    fee = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    free_over = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Delivery is free from this order value. Leave empty to always charge.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["fee", "name"]
        constraints = [
            models.UniqueConstraint(fields=["store", "name"], name="area_name_per_store")
        ]

    def __str__(self):
        return self.name

    def fee_for(self, goods_total):
        if self.free_over is not None and goods_total >= self.free_over:
            return Decimal(0)
        return self.fee


class Coupon(StoreOwned):
    class Kind(models.TextChoices):
        PERCENT = "percent", "Percent off"
        FLAT = "flat", "Amount off"

    code = models.CharField(max_length=30, help_text="Stored in capitals.")
    description = models.CharField(max_length=140)
    kind = models.CharField(max_length=10, choices=Kind)
    value = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(1)])
    min_spend = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["min_spend", "code"]
        constraints = [
            models.UniqueConstraint(fields=["store", "code"], name="coupon_code_per_store")
        ]

    def __str__(self):
        return self.code

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    @classmethod
    def running(cls):
        now = timezone.now()
        return cls.objects.filter(
            Q(starts_at=None) | Q(starts_at__lte=now),
            Q(ends_at=None) | Q(ends_at__gt=now),
            is_active=True,
        )

    def discount_on(self, goods_total):
        if goods_total < self.min_spend:
            return Decimal(0)
        if self.kind == self.Kind.PERCENT:
            off = (goods_total * self.value / 100).quantize(Decimal(1), ROUND_DOWN)
        else:
            off = self.value
        if self.max_discount is not None:
            off = min(off, self.max_discount)
        return min(off, goods_total)


class Order(StoreOwned):
    class Status(models.TextChoices):
        PLACED = "placed", "Order placed"
        CONFIRMED = "confirmed", "Confirmed"
        PACKED = "packed", "Packed"
        ON_THE_WAY = "on_the_way", "Out for delivery"
        READY = "ready", "Ready for pickup"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class Method(models.TextChoices):
        DELIVERY = "delivery", "Home delivery"
        PICKUP = "pickup", "Pick up from a store"

    class Payment(models.TextChoices):
        CASH = "cash", "Cash"
        WALLET_QR = "wallet_qr", "Wallet or bank QR"
        CARD = "card", "Card machine"

    class Slot(models.TextChoices):
        MORNING = "morning", "Morning, 7 am to 11 am"
        AFTERNOON = "afternoon", "Afternoon, 12 pm to 4 pm"
        EVENING = "evening", "Evening, 5 pm to 8 pm"

    number = models.CharField(max_length=12, unique=True, default=new_order_number, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    status = models.CharField(max_length=12, choices=Status, default=Status.PLACED)
    method = models.CharField(max_length=10, choices=Method)
    payment = models.CharField(max_length=10, choices=Payment)

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    area = models.ForeignKey(DeliveryArea, on_delete=models.PROTECT, null=True, blank=True)
    address = models.CharField(max_length=200, blank=True)
    landmark = models.CharField(max_length=120, blank=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, null=True, blank=True)
    date = models.DateField()
    slot = models.CharField(max_length=10, choices=Slot)
    notes = models.CharField(max_length=300, blank=True)

    goods_total = models.DecimalField(max_digits=10, decimal_places=2)
    coupon_code = models.CharField(max_length=30, blank=True)
    coupon_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    points_used = models.PositiveIntegerField(default=0)
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["store", "-created_at"], name="order_shop_newest_idx"),
            models.Index(fields=["store", "status"], name="order_shop_status_idx"),
        ]

    def __str__(self):
        return self.number

    def get_absolute_url(self):
        return reverse("order", args=[self.number])

    @property
    def is_pickup(self):
        return self.method == self.Method.PICKUP

    @property
    def is_open(self):
        return self.status not in (self.Status.COMPLETED, self.Status.CANCELLED)

    @property
    def can_cancel(self):
        """Customers may cancel until the order is packed."""
        return self.status in (self.Status.PLACED, self.Status.CONFIRMED)

    @property
    def route(self):
        """The statuses this order passes through, in order."""
        s = self.Status
        handover = s.READY if self.is_pickup else s.ON_THE_WAY
        return [s.PLACED, s.CONFIRMED, s.PACKED, handover, s.COMPLETED]

    @property
    def next_status(self):
        if not self.is_open:
            return None
        return self.route[self.route.index(self.status) + 1]


class OrderItem(models.Model):
    """A line of the bill. Name and price are copied so later edits do not change old bills."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(
        "products.Product", on_delete=models.SET_NULL, null=True, related_name="order_items"
    )
    name = models.CharField(max_length=200)
    unit_size = models.CharField(max_length=40, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.quantity} x {self.name}"

    @property
    def total(self):
        return self.price * self.quantity


class OrderEvent(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=12, choices=Order.Status)
    created_at = models.DateTimeField(auto_now_add=True)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.order} {self.status}"


class PointsEntry(StoreOwned):
    """One movement of a store's Club points; a member's balance there is the sum of them."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="points_entries"
    )
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True)
    points = models.IntegerField()
    reason = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "points entries"

    def __str__(self):
        return f"{self.points:+d} for {self.user}"

    @classmethod
    def balance_of(cls, user):
        if not user.is_authenticated:
            return 0
        return cls.objects.filter(user=user).aggregate(total=Sum("points"))["total"] or 0
