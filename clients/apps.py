from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ClientsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "clients"
    verbose_name = _("Clients")

    def ready(self):
        from django.db.models.signals import pre_delete

        from .models import Client

        def proteger_pieces(sender, instance, **kwargs):
            """Aucune suppression de client (écran, administration, script) n'emporte ses devis ou contrats."""
            instance._refuser_si_pieces()

        pre_delete.connect(proteger_pieces, sender=Client, dispatch_uid="clients_proteger_pieces")
