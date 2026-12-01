from django import forms
from django.contrib.auth.forms import (
    PasswordChangeForm,
    PasswordResetForm,
    UserCreationForm,
)
from django.contrib.auth.models import User


class UserRegistrationForm(UserCreationForm):
    first_name = forms.CharField(max_length=120)
    last_name = forms.CharField(max_length=120)
    email = forms.EmailField()

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "password1",
            "password2",
        ]


class UserPasswordChangeForm(PasswordChangeForm):
    class Meta:
        model = User
        fields = ["password1", "password2"]


class UserPasswordResetForm(PasswordResetForm):
    class Meta:
        model = User
        fields = ["email"]
