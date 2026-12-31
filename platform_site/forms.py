from django import forms

from .models import Enquiry


class EnquiryForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput)  # only bots fill this in

    class Meta:
        model = Enquiry
        fields = ["name", "email", "phone", "message"]
        labels = {"phone": "Phone (optional)", "message": "How can we help?"}
