from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import CustomDomain, Invitation, Store
from .places import COUNTRIES
from .scoping import claim


class StoreModelForm(forms.ModelForm):
    """A form for a store-owned row: "already taken" is checked within the current store."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            claim(self.instance)

    def _get_validation_exclusions(self):
        # Django skips a constraint when one of its fields is not on the form.
        return super()._get_validation_exclusions() - {"store"}


class OwnerForm(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class NewStoreForm(forms.ModelForm):
    class Meta:
        model = Store
        fields = ["name", "slug", "country", "city", "phone"]
        labels = {"name": "Store name", "slug": "Web address"}
        help_texts = {
            "slug": f"Small letters, digits and hyphens. Your store opens at "
            f"your-choice.{settings.MARTSUMMIT_DOMAIN}, and you can add your own domain later."
        }
        widgets = {"slug": forms.TextInput(attrs={"data-slug-from": "id_name"})}

    def clean_slug(self):
        return self.cleaned_data["slug"].strip().lower()

    def save(self, commit=True):
        country = COUNTRIES[self.cleaned_data["country"]]
        self.instance.currency = country.currency
        self.instance.time_zone = country.time_zone
        return super().save(commit)


class StoreSettingsForm(forms.ModelForm):
    facebook = forms.URLField(required=False, assume_scheme="https")
    instagram = forms.URLField(required=False, assume_scheme="https")
    tiktok = forms.URLField(required=False, assume_scheme="https", label="TikTok")

    class Meta:
        model = Store
        fields = [
            *("name", "tagline", "about", "policies", "logo", "brand_colour"),
            *("email", "phone", "address", "city", "country", "currency", "time_zone"),
            *("facebook", "instagram", "tiktok"),
            *("meta_title", "meta_description", "google_verification"),
        ]
        widgets = {
            "brand_colour": forms.TextInput(attrs={"type": "color"}),
            "about": forms.Textarea(attrs={"rows": 4}),
            "policies": forms.Textarea(attrs={"rows": 4}),
            "meta_description": forms.Textarea(attrs={"rows": 2, "maxlength": 160}),
        }


class DomainForm(forms.ModelForm):
    class Meta:
        model = CustomDomain
        fields = ["name"]
        labels = {"name": "Your domain"}
        widgets = {"name": forms.TextInput(attrs={"placeholder": "shop.example.com"})}

    def clean_name(self):
        name = self.cleaned_data["name"].strip().lower().rstrip(".")
        ours = settings.MARTSUMMIT_DOMAIN
        if name == ours or name.endswith(f".{ours}"):
            raise forms.ValidationError("Enter a domain that you own.")
        if self.instance.store.domains.filter(name=name).exists():
            raise forms.ValidationError("You have already added this domain.")
        return name


class InvitationForm(forms.ModelForm):
    class Meta:
        model = Invitation
        fields = ["email", "role"]
