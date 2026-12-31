import re
from datetime import timedelta

from django import forms
from django.utils import timezone

from stores.scoping import current_store

from .models import Branch, DeliveryArea, Order

DAYS_AHEAD = 7
# The hour after which a slot can no longer be booked for the same day.
SLOT_CLOSES = {Order.Slot.MORNING: 7, Order.Slot.AFTERNOON: 12, Order.Slot.EVENING: 17}


def clean_phone_number(text):
    """The number as bare digits. In Nepal it is also checked and loses the +977 prefix."""
    digits = re.sub(r"[\s\-()]", "", text)
    store = current_store()
    if store and store.country != "NP":
        digits = digits.removeprefix("+")
        if not re.fullmatch(r"\d{6,15}", digits):
            raise forms.ValidationError("Enter a phone number with 6 to 15 digits.")
        return digits
    digits = re.sub(r"^(\+?977)(?=\d{8,10}$)", "", digits)
    if not re.fullmatch(r"9[678]\d{8}|0\d{7,9}", digits):
        raise forms.ValidationError("Enter a 10-digit mobile number, such as 98XXXXXXXX.")
    return digits


class CheckoutForm(forms.ModelForm):
    use_points = forms.BooleanField(required=False)
    expected_goods_total = forms.DecimalField(widget=forms.HiddenInput)

    class Meta:
        model = Order
        fields = [
            *("method", "name", "phone", "email", "area", "address", "landmark", "branch"),
            *("date", "slot", "payment", "notes"),
        ]
        labels = {
            "name": "Full name",
            "phone": "Mobile number",
            "email": "Email (optional)",
            "area": "Delivery area",
            "address": "Street, tole and house number",
            "landmark": "Nearest landmark (optional)",
            "branch": "Store",
            "notes": "Order notes (optional)",
        }
        widgets = {
            "method": forms.RadioSelect,
            "payment": forms.RadioSelect,
            "slot": forms.RadioSelect,
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "address": forms.TextInput(attrs={"autocomplete": "street-address"}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Drop the "---------" radio Django adds to choice fields without a default.
        for name, choices in (
            ("method", Order.Method.choices),
            ("payment", Order.Payment.choices),
            ("slot", Order.Slot.choices),
        ):
            self.fields[name].choices = choices
        self.fields["area"].queryset = DeliveryArea.objects.filter(is_active=True)
        self.fields["area"].empty_label = "Choose your area"
        self.fields["branch"].queryset = Branch.objects.filter(is_active=True)
        self.fields["branch"].empty_label = "Choose a store"
        today = timezone.localdate()
        self.fields["date"].widget.attrs.update(
            min=today.isoformat(), max=(today + timedelta(days=DAYS_AHEAD)).isoformat()
        )

    def clean_phone(self):
        return clean_phone_number(self.cleaned_data["phone"])

    def clean_date(self):
        date, today = self.cleaned_data["date"], timezone.localdate()
        if not today <= date <= today + timedelta(days=DAYS_AHEAD):
            raise forms.ValidationError(f"Choose a day within the next {DAYS_AHEAD} days.")
        return date

    def clean(self):
        data = super().clean()
        if data.get("method") == Order.Method.DELIVERY:
            data["branch"] = None
            if not data.get("area") and "area" not in self.errors:
                self.add_error("area", "Choose the area we should deliver to.")
            if not data.get("address"):
                self.add_error("address", "Enter the address we should deliver to.")
        elif data.get("method") == Order.Method.PICKUP:
            data["area"], data["address"], data["landmark"] = None, "", ""
            if not data.get("branch") and "branch" not in self.errors:
                self.add_error("branch", "Choose the store you will collect from.")
        now, slot = timezone.localtime(), data.get("slot")
        if slot and data.get("date") == now.date() and now.hour >= SLOT_CLOSES[slot]:
            self.add_error("slot", "That time has passed for today. Choose a later time or day.")
        return data


class TrackForm(forms.Form):
    number = forms.CharField(label="Order number", max_length=12)
    phone = forms.CharField(label="Mobile number used on the order", max_length=20)

    def clean_number(self):
        return self.cleaned_data["number"].strip().upper()

    def clean_phone(self):
        return clean_phone_number(self.cleaned_data["phone"])


def first_open_slot():
    """The soonest day and slot that can still be booked."""
    now = timezone.localtime()
    for slot, closes in SLOT_CLOSES.items():
        if now.hour < closes:
            return now.date(), slot
    return now.date() + timedelta(days=1), Order.Slot.MORNING
