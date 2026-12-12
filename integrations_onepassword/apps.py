from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class IntegrationsOnePasswordConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "integrations_onepassword"
    verbose_name = _("Intégration 1Password")

    def ready(self):
        from django.db.models.signals import post_init, post_save

        from clients.models import Client

        from . import signaux
        post_init.connect(signaux.retenir_statut, sender=Client, dispatch_uid="onepassword_statut")
        post_save.connect(signaux.apres_enregistrement, sender=Client, dispatch_uid="onepassword_coffre")
