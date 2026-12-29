"""Connecteur 1Password : un coffre par client, créé tout seul, et lecture des secrets.

Compte de service 1Password (pas Connect, qui ne sait pas créer de coffre) avec le droit
« créer des coffres ». À l'arrivée d'un client (création, ou passage au statut Client) :
coffre « <code> - <nom> », accès du groupe des techniciens, note « Lisez-moi » et mots de passe
de l'image disque et de la copie PDF. Mode d'emploi pas à pas : integrations_onepassword/README.md.
"""
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from integrations.base import Champ, Connecteur, ErreurConnecteur, Secret, Synchro
from integrations.registre import enregistrer

from . import coffres, sdk

MAX_PAR_PASSAGE = 20  # coffres créés par synchronisation, pour rester loin des limites de 1Password


@enregistrer
class OnePassword(Connecteur):
    code = "onepassword"
    nom = "1Password"
    editeur = "1Password (AgileBits)"
    categorie = gettext_lazy("Secrets")
    description = gettext_lazy("Un coffre 1Password par client, créé automatiquement à son arrivée, "
                               "avec l'accès de vos techniciens et une nomenclature commune.")
    icone = "cadenas"
    site = "https://1password.com"
    aide = gettext_lazy(
        "Dans 1Password (compte administrateur) : Developer › Service accounts › New service account. "
        "Cochez « Can create vaults » et donnez la lecture des coffres clients existants : ces droits ne se "
        "changent plus ensuite. Le jeton (ops_…) se colle dans « Clés et secrets », sur cette page. "
        "L'identifiant du groupe des techniciens se lit avec « op group get \"Techniciens\" » "
        "ou dans l'adresse de la page du groupe sur 1password.com.")
    module = "documentation"
    champs = (
        Champ("groupe_id", gettext_lazy("Identifiant du groupe des techniciens"),
              aide=gettext_lazy("Groupe 1Password qui reçoit l'accès à chaque nouveau coffre. Vide : personne d'autre "
                                "que le compte de service (et les administrateurs si la case est cochée).")),
        Champ("droits", gettext_lazy("Droits du groupe sur les nouveaux coffres"), type="choix", defaut="edition",
              choix=(("lecture", gettext_lazy("Voir et copier")),
                     ("edition", gettext_lazy("Voir, créer et modifier (sans supprimer)")),
                     ("gestion", gettext_lazy("Tout, suppression comprise")))),
        Champ("acces_admins", gettext_lazy("Les administrateurs 1Password voient les nouveaux coffres"),
              type="case", defaut=True),
        Champ("elements_depart", gettext_lazy("Poser la note « Lisez-moi » et générer les mots de passe de l'image "
                                              "disque et de la copie PDF"), type="case", defaut=True),
        Champ("des_le_prospect", gettext_lazy("Créer le coffre dès le statut Prospect (sinon : au statut Client)"),
              type="case", defaut=False),
        Champ("sans_particuliers", gettext_lazy("Pas de coffre automatique pour les particuliers"),
              type="case", defaut=False,
              aide=gettext_lazy("Le coffre d'un particulier se crée alors à la demande, par le bouton « Créer le coffre » "
                                "de sa fiche.")),
        Champ("creer_existants", gettext_lazy("Créer aussi les coffres des clients déjà présents dans le PSA"),
              type="case", defaut=False,
              aide=gettext_lazy("La synchronisation retrouve d'abord les coffres existants par leur nom : aucun doublon "
                                "si le compte de service peut les lire.")),
        Champ("lecture_secrets", gettext_lazy("Lire les secrets par le compte de service (à la place de Connect)"),
              type="case", defaut=False),
    )
    secrets = (Secret("jeton", gettext_lazy("Jeton du compte de service")),)
    synchros = (
        Synchro("coffres", gettext_lazy("Coffres"), sens="sortant", intervalle=15,
                description=gettext_lazy("Crée les coffres restés en attente, retrouve ceux qui existent déjà.")),
    )
    urls = "integrations_onepassword.urls"
    menu = ((gettext_lazy("Nomenclature"), "onepassword_nomenclature"),)
    panneau_client = "integrations_onepassword/panneau.html"

    def tester_connexion(self):
        try:
            existants = coffres.coffres_existants(self)
        except sdk.Erreur1Password as e:
            raise ErreurConnecteur(str(e)) from e
        return _("Connecté : %(n)s coffre(s) visibles par le compte de service.") % {"n": len(existants)}

    def synchroniser(self, action, journal):
        from clients.models import Client
        from integrations.models import LienExterne
        try:
            existants = coffres.coffres_existants(self)
        except sdk.Erreur1Password as e:
            raise ErreurConnecteur(str(e)) from e
        lies = set(LienExterne.objects.filter(integration=coffres.CODE, genre=coffres.GENRE)
                   .exclude(id_externe__startswith=coffres.ATTENTE).values_list("client_id", flat=True))
        en_attente = set(LienExterne.objects.filter(integration=coffres.CODE, genre=coffres.GENRE,
                                                    id_externe__startswith=coffres.ATTENTE)
                         .values_list("client_id", flat=True))
        a_voir = Client.objects.exclude(pk__in=lies).exclude(code_client="").order_by("code_client")
        if not self.reglage("creer_existants"):
            a_voir = a_voir.filter(pk__in=en_attente)
        crees = 0
        for client in a_voir:
            if not coffres.concerne(self, client) and client.pk not in en_attente:
                journal.ignore()
                continue
            if crees >= MAX_PAR_PASSAGE and not coffres.chercher(existants, client):
                journal.note(_("Limite de %(n)s coffres par passage atteinte : la suite au prochain.") % {"n": MAX_PAR_PASSAGE})
                break
            try:
                _l, cree, avertissements = coffres.creer(self, client, existants)
            except sdk.Erreur1Password as e:
                journal.erreur(f"{client.code_client} : {e}")
                continue
            if cree:
                crees += 1
                journal.cree()
            else:
                journal.maj()
            for a in avertissements:
                journal.note(f"{client.code_client} : {a}")

    def contexte_client(self, client, request):
        lien = coffres.lien(client)
        return {"lien": lien, "en_attente": bool(lien and lien.id_externe.startswith(coffres.ATTENTE)),
                "concerne": coffres.concerne(self, client),
                "particulier_exclu": coffres.particulier_exclu(self, client),
                "avertissements": (lien.donnees or {}).get("avertissements") if lien else None}
