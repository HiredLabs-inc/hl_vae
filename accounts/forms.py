"""Accounts forms (DES-012)."""

from allauth.account.adapter import get_adapter
from allauth.account.forms import RequestLoginCodeForm, ResetPasswordForm
from allauth.core import context
from django import forms
from django.conf import settings
from django.contrib.auth.models import User

from . import turnstile


class HoneypotInput(forms.TextInput):
    """A text input people never see (CSS hides .honeypot) but bots fill in."""

    def __init__(self):
        super().__init__(
            attrs={"autocomplete": "off", "tabindex": "-1", "class": "honeypot"}
        )


class BotCheckForm(forms.Form):
    """Honeypot plus Cloudflare Turnstile. Templates include
    components/bot_check.html to render the widget. Pass request= so Cloudflare
    also gets the client IP; allauth's views don't, so the current request is
    used instead."""

    BOT_CHECK_ERROR = "We couldn't confirm you're a person. Please try again."

    website = forms.CharField(
        required=False, label="Leave this empty", widget=HoneypotInput()
    )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    @property
    def turnstile_site_key(self):
        return settings.TURNSTILE_SITE_KEY

    def clean(self):
        cleaned_data = super().clean()
        request = self.request or getattr(context, "request", None)
        remote_ip = get_adapter().get_client_ip(request) if request else None
        if cleaned_data.get("website") or not turnstile.verify(
            self.data.get(turnstile.RESPONSE_FIELD), remote_ip
        ):
            raise forms.ValidationError(self.BOT_CHECK_ERROR, code="bot_check")
        return cleaned_data


class SignupEmailForm(BotCheckForm):
    # User.username holds the email and is limited to 150 characters.
    email = forms.EmailField(
        max_length=150,
        label="Email",
        widget=forms.EmailInput(
            attrs={"autocomplete": "email", "placeholder": "you@example.com"}
        ),
    )

    field_order = ["email", "website"]

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class BotCheckedResetPasswordForm(BotCheckForm, ResetPasswordForm):
    field_order = ["email", "website"]


class BotCheckedRequestLoginCodeForm(BotCheckForm, RequestLoginCodeForm):
    field_order = ["email", "website"]


class ProfileForm(forms.ModelForm):
    """The name on the account. First and last name make a profile complete."""

    class Meta:
        model = User
        fields = ["first_name", "last_name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.fields:
            self.fields[name].required = True
            self.fields[name].widget.attrs["autocomplete"] = (
                "given-name" if name == "first_name" else "family-name"
            )
