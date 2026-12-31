from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import profile


class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class UserUpdateForm(forms.ModelForm):
    email = forms.EmailField()
    current_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        required=False,
        strip=False,
        help_text="Needed only to change your email address.",
    )

    class Meta:
        model = User
        fields = ["username", "email"]

    def clean(self):
        # A new address can reset the password, so a borrowed session must not be able to set it.
        data = super().clean()
        if "email" in self.changed_data and "email" in data:
            stored = User.objects.get(pk=self.instance.pk)
            if not stored.check_password(data.get("current_password", "")):
                self.add_error("current_password", "Enter your password to change your email.")
        return data


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = profile
        fields = ["image"]
