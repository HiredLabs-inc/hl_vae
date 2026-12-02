from django.contrib.auth.models import User
from django.db import models


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    is_reviewer = models.BooleanField(default=False)

    class Meta:
        ordering = ["user"]

    def __str__(self):
        return f"{self.user}"
