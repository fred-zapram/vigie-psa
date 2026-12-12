from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DroitsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "droits"
    verbose_name = _("Droits d'accès")

    def ready(self):
        from django.db.models.signals import post_migrate
        post_migrate.connect(creer_modules, sender=self)

        from espace.templatetags.espace import ICONES
        ICONES.update({
            "projet": '<path d="M4 5h16M4 12h10M4 19h6"/><circle cx="18" cy="16" r="3"/><path d="m20.2 18.2 1.8 1.8"/>',
            "produits": '<path d="M12 3 3 7.5v9L12 21l9-4.5v-9z"/><path d="M3 7.5 12 12l9-4.5M12 12v9"/>',
            "poignee": '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>',
            "droits": '<path d="M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6z"/><path d="m8.8 12 2.3 2.3 4.4-4.6"/>',
            "utilisateurs": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5"/>'
                            '<path d="M16 4.7a3.5 3.5 0 0 1 0 6.6M18.5 14.9c1.7.8 2.7 2.5 3 5.1"/>',
            "inviter": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5 1.6 0 3 .4 4.1 1.2"/>'
                       '<path d="M18 13v7M14.5 16.5h7"/>',
            "photo": '<path d="M4 8h3l1.6-2.5h6.8L17 8h3v11H4z"/><circle cx="12" cy="13.5" r="3.5"/>',
            "smartphone": '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 18.5h3"/>',
            "cle": '<circle cx="8" cy="15" r="4.5"/><path d="m11.2 11.8 8.3-8.3M16.5 6.5l2.5 2.5M14 9l2 2"/>',
            "bloquer": '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>',
        })


def creer_modules(**kwargs):
    from .modules import creer_modules_manquants
    creer_modules_manquants()
