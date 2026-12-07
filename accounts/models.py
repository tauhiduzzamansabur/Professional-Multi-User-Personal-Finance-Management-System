from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    email = models.EmailField(unique=True)
    preferred_currency = models.CharField(max_length=3, default="USD")
    timezone_name = models.CharField(max_length=64, default="UTC")

    def __str__(self):
        return self.get_full_name() or self.username