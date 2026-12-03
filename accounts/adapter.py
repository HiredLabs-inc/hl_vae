"""django-allauth adapter (DES-012)."""

from allauth.account.adapter import DefaultAccountAdapter
from django.core.exceptions import PermissionDenied


class AccountAdapter(DefaultAccountAdapter):
    def populate_username(self, request, user):
        # The email address is the username, so nobody ever types one and
        # admin login (ModelBackend, by username) still works.
        user.username = (user.email or "").lower()

    def is_open_for_signup(self, request):
        # Signup goes through accounts.signup (email link first, then password).
        return False

    def get_client_ip(self, request):
        # Clients can send their own X-Forwarded-For. Cloud Run appends the real
        # client address, so trust only the last entry, as hl_main does.
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        ip = x_forwarded_for.split(",")[-1].strip() if x_forwarded_for else ""
        ip = ip or request.META.get("REMOTE_ADDR")
        if not ip:
            raise PermissionDenied("Unable to determine client IP address")
        return ip
