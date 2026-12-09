"""Signup: email first, password after the emailed link is followed (DES-012).
Ported from hl_main's userprofile/signup.py, without onboarding or reminders.

1. signup_view: email + bot check -> PendingSignup, email a signed link, show
   the "check your email" page. An email that already has an account gets a
   "log in or reset your password" email instead; the page looks the same.
2. signup_sent_view: that page, with Resend and "use a different email".
3. signup_complete_view: the link -> set a password -> create the verified
   User and its Profile, log in, then edit profile.
4. profile_edit_view: first name, last name, go home.
"""

import logging
import smtplib

from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from allauth.core import ratelimit
from django.contrib.auth import login
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.models import User
from django.contrib.sites.shortcuts import get_current_site
from django.core import signing
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SignupEmailForm
from .models import PendingSignup, Profile

logger = logging.getLogger(__name__)

LINK_MAX_AGE = 7 * 24 * 60 * 60
TOKEN_SALT = "accounts.signup"
SESSION_EMAIL = "signup_email"
SEND_ERROR = "We couldn't send the email just now. Please try again in a minute."
TOO_MANY_EMAILS = (
    "Too many emails were sent to this address. Please try again in an hour."
)


def make_token(pending):
    # The row id ties the link to this PendingSignup, so links from a replaced
    # row (see send_signup_email) stop working.
    return signing.dumps({"id": pending.pk, "email": pending.email}, salt=TOKEN_SALT)


def read_token(token):
    """(payload, expired) for a validly signed token, or (None, False)."""
    try:
        payload = signing.loads(token, salt=TOKEN_SALT, max_age=LINK_MAX_AGE)
        expired = False
    except signing.SignatureExpired:
        payload, expired = signing.loads(token, salt=TOKEN_SALT), True
    except signing.BadSignature:
        return None, False
    if not isinstance(payload, dict) or not {"id", "email"} <= payload.keys():
        return None, False
    return payload, expired


def account_exists(email):
    return (
        User.objects.filter(email__iexact=email).exists()
        or User.objects.filter(username__iexact=email).exists()
        or EmailAddress.objects.filter(email__iexact=email).exists()
    )


def send_signup_email(request, email):
    """Email a signup link, or a login/reset reminder if the address already has
    an account. Returns an error message for the user, or None on success."""
    if not ratelimit.consume(request, action="signup_email", key=email):
        return TOO_MANY_EMAILS

    context = {"email": email, "current_site": get_current_site(request)}
    pending = None
    if account_exists(email):
        template = "account/email/signup_existing"
        context["login_url"] = request.build_absolute_uri(reverse("account_login"))
        context["reset_url"] = request.build_absolute_uri(
            reverse("account_reset_password")
        )
    else:
        template = "account/email/signup_link"
        pending, _ = PendingSignup.objects.get_or_create(email=email)
        if pending.completed_at:
            # Completed before, but the account was deleted since: start over.
            pending.delete()
            pending = PendingSignup.objects.create(email=email)
        context["signup_url"] = request.build_absolute_uri(
            reverse("accounts:signup_complete", args=[make_token(pending)])
        )

    try:
        get_adapter(request).send_mail(template, email, context)
    except (smtplib.SMTPException, OSError) as e:
        logger.exception("Signup email to %s failed", email)
        if pending:
            pending.last_error = f"{timezone.now():%Y-%m-%d %H:%M} {e!r}"
            pending.save(update_fields=["last_error"])
        return SEND_ERROR

    if pending:
        pending.last_sent_at = timezone.now()
        pending.send_count += 1
        pending.last_error = ""
        pending.save(update_fields=["last_sent_at", "send_count", "last_error"])
    return None


def signup_view(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupEmailForm(
        request.POST or None,
        request=request,
        initial={"email": request.GET.get("email", "")},
    )
    if request.method == "POST":
        too_many = ratelimit.consume_or_429(request, action="signup")
        if too_many:
            return too_many
        if form.is_valid():
            email = form.cleaned_data["email"]
            request.session[SESSION_EMAIL] = email
            error = send_signup_email(request, email)
            if error:
                return render(
                    request,
                    "account/signup_sent.html",
                    {"email": email, "error": error},
                )
            return redirect("accounts:signup_sent")
    return render(request, "account/signup.html", {"form": form})


def signup_sent_view(request):
    """'Check your email'. POST resends to the address saved in the session."""
    email = request.session.get(SESSION_EMAIL)
    if not email:
        return redirect("accounts:signup")
    context = {"email": email}
    if request.method == "POST":
        context["error"] = send_signup_email(request, email)
        context["resent"] = not context["error"]
    return render(request, "account/signup_sent.html", context)


@require_POST
def signup_change_email_view(request):
    request.session.pop(SESSION_EMAIL, None)
    return redirect("accounts:signup")


def _invalid(request, email, **flags):
    return render(
        request, "account/signup_link_invalid.html", {"email": email, **flags}
    )


def signup_complete_view(request, token):
    payload, expired = read_token(token)
    email = payload and payload["email"]
    if payload is None or expired:
        return _invalid(request, email, expired=expired)
    if account_exists(email):
        return _invalid(request, email, used=True)
    pending = PendingSignup.objects.filter(
        pk=payload["id"], email=email, completed_at__isnull=True
    ).first()
    if pending is None:
        # Replaced by a newer signup, or deleted.
        return _invalid(request, email)

    user = User(username=email, email=email)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # Lock the row so a double submit can't create two users.
            pending = (
                PendingSignup.objects.select_for_update()
                .filter(pk=pending.pk, completed_at__isnull=True)
                .first()
            )
            if pending is None or account_exists(email):
                return _invalid(request, email, used=True)
            form.save()  # the post_save signal creates the Profile
            Profile.objects.get_or_create(user=user)
            EmailAddress.objects.create(
                user=user, email=email, verified=True, primary=True
            )
            pending.completed_at = timezone.now()
            pending.save(update_fields=["completed_at"])
        request.session.pop(SESSION_EMAIL, None)
        login(
            request, user, backend="allauth.account.auth_backends.AuthenticationBackend"
        )
        return redirect("accounts:profile_edit")
    return render(
        request, "account/signup_set_password.html", {"form": form, "email": email}
    )
