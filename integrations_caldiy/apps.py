from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class IntegrationsCaldiyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "integrations_caldiy"
    verbose_name = _("Intégration Cal.diy")
