"""Connecteur Cal.diy : une réservation prise sur la page publique crée ou retrouve le client.

Cal.diy prévient le PSA par un webhook signé, reçu par commandes.views.webhook_caldiy (une seule adresse
pour les tickets, le portail, les bons de commande et ce connecteur). L'interrupteur du connecteur ne
commande que la création des prospects : les autres usages du webhook marchent sans lui.
"""
from urllib.parse import urlsplit

from django.conf import settings
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from integrations.base import Champ, Connecteur, Secret
from integrations.registre import enregistrer

ACTION_RESERVATION = "reservation"


@enregistrer
class Caldiy(Connecteur):
    code = "caldiy"
    nom = "Cal.diy"
    editeur = "Cal.diy"
    categorie = gettext_lazy("Prise de rendez-vous")
    module = "commercial"
    description = gettext_lazy("Un rendez-vous pris sur votre page de réservation retrouve le client, ou crée le "
                               "prospect et son contact.")
    icone = "rdv"
    site = "https://github.com/calcom/cal.diy"
    aide = gettext_lazy("Le client est cherché par l'e-mail, puis le domaine de l'adresse, puis le nom. S'il n'existe "
                        "pas, le PSA crée un prospect avec son contact. Le rendez-vous s'ajoute à ses relances.")
    champs = (
        Champ("types", gettext_lazy("Types de rendez-vous concernés"),
              aide=gettext_lazy("Fin de l'adresse de chaque type, séparées par des virgules (ex. decouverte, "
                                "rdv-commercial). Vide : tous.")),
    )
    secrets = (Secret("webhook", gettext_lazy("Secret du webhook"), variable="CALDIY_WEBHOOK_SECRET",
                      aide=gettext_lazy("Le même que dans Cal.diy, Paramètres › Développeur › Webhooks.")),)
    bloc_reglages = "integrations_caldiy/bloc_webhook.html"

    def secret_serveur(self, s):
        return (settings.CALDIY_WEBHOOK_SECRET or "").strip()

    def type_concerne(self, type_rdv):
        types = {t.strip().strip("/").rsplit("/", 1)[-1].lower()
                 for t in str(self.reglage("types") or "").split(",") if t.strip()}
        return not types or (type_rdv or "").strip().lower() in types

    def derniere_reception(self):
        return self.integration.journal.filter(action=ACTION_RESERVATION).first()

    def tester_connexion(self):
        """Cal.diy appelle le PSA, pas l'inverse : on vérifie que son serveur répond et ce qui a été reçu."""
        base = (settings.CALDIY_URL or "").rstrip("/")
        debut = ""
        if base:
            self.requete("GET", base + "/", timeout=10, brut=True)
            debut = _("%(hote)s répond.") % {"hote": urlsplit(base).hostname} + " "
        recue = self.derniere_reception()
        if recue is None:
            return debut + _("Aucune notification reçue pour l'instant : lancez le test du webhook depuis Cal.diy.")
        return debut + _("Dernière notification reçue le %(quand)s.") % {
            "quand": formats.date_format(timezone.localtime(recue.debut), "DATETIME_FORMAT")}

    def contexte_reglages(self, request):
        return {"adresse": request.build_absolute_uri(reverse("caldiy_webhook")),
                "recue": self.derniere_reception()}
