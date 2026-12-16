from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def __str__(self):
        return f"{self.user}"

    @property
    def is_complete(self):
        """Whether the profile has what VAE needs to credit the user's work.

        For now that's a first and last name on the User (DES-012). DES-013
        decides the full rule; keep it in this one place.
        """
        return bool(self.user.first_name.strip() and self.user.last_name.strip())

    @property
    def initials(self):
        """First letters of the user's first and last name, or "" without a name."""
        names = (self.user.first_name.strip(), self.user.last_name.strip())
        return "".join(name[:1] for name in names).upper()


class PendingSignup(models.Model):
    """An email address that started signup. The User is created only when the
    emailed link is followed and a password is set (see accounts/signup.py)."""

    # User.username holds the email and is limited to 150 characters.
    email = models.EmailField(max_length=150, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    send_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.email
