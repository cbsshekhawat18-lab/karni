from __future__ import annotations

from django.apps import AppConfig


class GiftappConfig(AppConfig):
    name = "tests.giftapp"
    label = "giftapp"
    default_auto_field = "django.db.models.BigAutoField"
