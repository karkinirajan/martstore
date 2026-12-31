from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from stores import throttle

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
        help_text="Needed only to change your username or email.",
    )

    class Meta:
        model = User
        fields = ["username", "email"]

    def clean(self):
        # These open the account in every store, so a borrowed session must not change them.
        data = super().clean()
        if {"username", "email"} & set(self.changed_data) and not self.errors:
            account = str(self.instance.pk)
            if throttle.too_many("password", account, 8):
                self.add_error("current_password", "Too many tries. Wait 15 minutes.")
            elif not self.instance.check_password(data["current_password"]):
                throttle.count("password", account, minutes=15)
                self.add_error("current_password", "Enter your password to make this change.")
        return data


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = profile
        fields = ["image"]
