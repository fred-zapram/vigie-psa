from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DocumentsProjetConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "documents_projet"
    verbose_name = _("Documents de projet")

    def ready(self):
        from . import signaux  # noqa: F401 (branche les receivers)
