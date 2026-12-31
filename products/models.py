import re
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils.text import slugify

from stores.scoping import StoreManager, StoreOwned, StoreQuerySet, claim
from stores.validators import reasonable_image

LOW_STOCK_AT = 10


class Artwork(models.Model):
    """Which drawing in ``static/img/packs.svg`` to show, and its two colours."""

    art = models.CharField(max_length=30, default="box")
    art_color = models.CharField(max_length=7, default="#1f5fbf")
    art_accent = models.CharField(max_length=7, default="#f5c518")

    class Meta:
        abstract = True


class Department(StoreOwned, Artwork):
    name = models.CharField(max_length=80)
    name_ne = models.CharField("Nepali name", max_length=120, blank=True)
    slug = models.SlugField(max_length=90)
    tagline = models.CharField(max_length=140, blank=True)
    color = models.CharField("aisle sign colour", max_length=7, default="#1a2456")
    aisle = models.PositiveSmallIntegerField("aisle number")

    class Meta:
        ordering = ["aisle"]
        constraints = [
            models.UniqueConstraint(fields=["store", "slug"], name="department_slug_per_store"),
            models.UniqueConstraint(fields=["store", "name"], name="department_name_per_store"),
            models.UniqueConstraint(fields=["store", "aisle"], name="department_aisle_per_store"),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("department", args=[self.slug])


class Category(StoreOwned, Artwork):
    department = models.ForeignKey(Department, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)
    name_ne = models.CharField("Nepali name", max_length=120, blank=True)
    slug = models.SlugField(max_length=90)
    keywords = models.CharField(
        max_length=200, blank=True, help_text="Extra search words, such as romanised Nepali names."
    )
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["department__aisle", "position", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint(fields=["store", "slug"], name="category_slug_per_store")
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("category", args=[self.department.slug, self.slug])


class Brand(StoreOwned):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["store", "slug"], name="brand_slug_per_store"),
            models.UniqueConstraint(fields=["store", "name"], name="brand_name_per_store"),
        ]

    def __str__(self):
        return self.name


class ProductQuerySet(StoreQuerySet):
    def on_sale_floor(self):
        """Products a customer may see: switched on, shelved in a category and priced."""
        return self.filter(is_active=True, price__gt=0, category__isnull=False)

    def for_cards(self):
        return self.select_related("brand", "category__department")

    def discounted(self):
        return self.filter(mrp__gt=F("price"))

    def search(self, text):
        """Every word must match somewhere, so ``wai wai chicken`` narrows as you type."""
        found = self
        for word in text.split()[:8]:
            found = found.filter(
                Q(name__icontains=word)
                | Q(brand__name__icontains=word)
                | Q(p_sku__iexact=word)
                | Q(unit_size__icontains=word)
                | Q(category__name__icontains=word)
                | Q(category__name_ne__icontains=word)
                | Q(category__keywords__icontains=word)
            )
        return found


class Product(StoreOwned, Artwork):
    p_sku = models.CharField("SKU", max_length=255)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, blank=True)
    brand = models.ForeignKey(
        Brand, on_delete=models.SET_NULL, null=True, blank=True, related_name="products"
    )
    # Nullable only for rows created before the shop had categories; the form requires it.
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, null=True, related_name="products"
    )
    variant = models.CharField(max_length=80, blank=True)
    unit_size = models.CharField("size", max_length=40, blank=True)
    description = models.TextField()
    price = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
    mrp = models.DecimalField(
        "MRP",
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)],
        help_text="Printed price. Leave at 0 when there is no discount to show.",
    )
    quantity = models.IntegerField("stock")
    location = models.CharField(max_length=255)
    action = models.CharField("last stock action", max_length=255)
    image = models.ImageField(
        upload_to="products",
        blank=True,
        validators=[reasonable_image],
        help_text="Replaces the drawing. Google shows products with a photo more often.",
    )
    is_active = models.BooleanField("on sale", default=True)
    is_featured = models.BooleanField(default=False)
    date_created = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StoreManager.from_queryset(ProductQuerySet)()

    class Meta:
        db_table = "products"
        ordering = ["-date_created", "-id"]
        verbose_name = "Product"
        verbose_name_plural = "Products"
        indexes = [
            models.Index(fields=["store", "is_active", "category"], name="product_shop_floor_idx"),
            models.Index(fields=["store", "p_sku"], name="product_shop_sku_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["store", "slug"], name="product_slug_per_store")
        ]

    def __str__(self):
        return self.name or self.p_sku

    def save(self, *args, **kwargs):
        claim(self)
        if not self.slug:
            self.slug = self._free_slug()
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = {*kwargs["update_fields"], "slug"}
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("product", args=[self.slug])

    def _free_slug(self):
        base = slugify(f"{self.name or self.p_sku} {self.unit_size}")[:200] or "product"
        slug, n = base, 2
        taken = Product.all_stores.filter(store_id=self.store_id)
        while taken.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f"{base}-{n}", n + 1
        return slug

    @property
    def in_stock(self):
        return self.quantity > 0

    @property
    def is_low(self):
        return 0 < self.quantity <= LOW_STOCK_AT

    @property
    def saving(self):
        return max(self.mrp - self.price, Decimal(0))

    @property
    def discount_percent(self):
        return int(self.saving * 100 / self.mrp) if self.saving else 0

    @property
    def unit_price(self):
        """``(price, "kg")`` for a weighed or poured size, or None when it adds nothing."""
        match = re.fullmatch(r"(?:(\d+) x )?(\d+(?:\.\d+)?) (kg|g|L|ml)", self.unit_size)
        if not match:
            return None
        amount = Decimal(match[2]) * int(match[1] or 1)
        unit = {"g": "kg", "ml": "L"}.get(match[3], match[3])
        if match[3] in ("g", "ml"):
            amount /= 1000
        if amount in (0, 1):
            return None
        return (self.price / amount).quantize(Decimal(1), ROUND_HALF_UP), unit


class WishlistItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist"
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="wishlisted_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="one_wish_per_product")
        ]

    def __str__(self):
        return f"{self.user} wants {self.product}"


class Review(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews"
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["user", "product"], name="one_review_per_product")
        ]

    def __str__(self):
        return f"{self.rating} stars for {self.product}"
