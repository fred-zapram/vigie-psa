"""Connecteur Mosyle (MDM Apple) de la marketplace des intégrations."""
from integrations.base import Champ, Connecteur, Secret, Synchro
from integrations.registre import enregistrer

from .api import URL_PAR_DEFAUT
from django.utils.translation import gettext_lazy as _


@enregistrer
class Mosyle(Connecteur):
    code = "mosyle"
    nom = "Mosyle"
    editeur = "Mosyle"
    categorie = _("Appareils Apple")
    description = (_("Les Mac, iPhone et iPad gérés de chaque client sur sa fiche : modèle, système, "
                   "utilisateur, dernier contact."))
    icone = "ordinateur"
    site = "https://mosyle.com"
    aide = (_("Un compte Mosyle par client (prestataire, MSP) : laissez cet écran vide et rangez la clé de chaque "
            "client dans son coffre 1Password, élément « API - Mosyle - Nom du client ». Un seul compte Mosyle pour tous : créez dans "
            "Organization › API Integration un jeton (montré une seule fois) et un administrateur dédié aux droits "
            "limités, sans code à usage unique, puis étiquetez les appareils du code client."))
    module = "support"
    champs = (
        Champ("url_api", _("Adresse de l'API"), type="url", defaut=URL_PAR_DEFAUT,
              aide=_("Mosyle Business. Pour Mosyle Manager (écoles) : https://managerapi.mosyle.com/v2.")),
        Champ("email", _("E-mail de l'administrateur Mosyle"), type="email",
              aide=_("Compte de votre société. Laisser vide si chaque client a son propre compte Mosyle.")),
    )
    secrets = (
        Secret("jeton", _("Jeton d'accès (accessToken)"), obligatoire=False,
               aide=_("Organization › API Integration de la console Mosyle.")),
        Secret("mot_de_passe", _("Mot de passe de l'administrateur Mosyle"), obligatoire=False),
    )
    synchros = (
        Synchro("appareils", _("Appareils des clients"), sens="entrant", intervalle=360,
                description=_("Remplace la liste des appareils de chaque client relié, toutes les 6 heures.")),
        Synchro("cles", _("Clés des clients"), sens="entrant", intervalle=1440,
                description=_("Vérifie dans 1Password que la clé Mosyle de chaque client est présente et complète, sans "
                              "appeler Mosyle ni enregistrer de valeur.")),
    )
    urls = "integrations_mosyle.urls"
    panneau_client = "integrations_mosyle/panneau.html"
    bloc_reglages = "integrations_mosyle/bloc_cles.html"

    # Fixé par l'écran d'un client pour ne synchroniser que lui (voir views.py).
    limiter_a = None

    def identifiants_zapram(self):
        from .api import Identifiants
        return Identifiants(jeton_acces=self.secret("jeton"), email=self.reglage("email") or "",
                            mot_de_passe=self.secret("mot_de_passe"), url=self.reglage("url_api") or URL_PAR_DEFAUT)

    def tester_connexion(self):
        from .synchro import tester_connexion
        return tester_connexion(self)

    def synchroniser(self, action, journal):
        from .synchro import synchroniser
        if action == "cles":
            from documentation import onepassword

            from .cles import relire_tout
            if not onepassword.actif():
                journal.note(_("1Password n'est pas branché au PSA : aucune clé de client à lire."))
                return
            relire_tout(journal)
            return
        synchroniser(self, journal, client=self.limiter_a)

    def contexte_reglages(self, request):
        from .etats import compter, lignes
        return {"comptes": compter(lignes())}

    def contexte_client(self, client, request):
        from .forms import LienMosyleForm
        from .models import LienMosyle
        lien = LienMosyle.objects.filter(client=client).first()
        appareils = list(client.appareils_mosyle.all())
        return {
            "lien": lien, "appareils": appareils,
            "silencieux": sum(1 for a in appareils if a.silencieux),
            "form": LienMosyleForm(instance=lien or LienMosyle(client=client)),
            "compte_zapram": self.identifiants_zapram().complets(),
        }
