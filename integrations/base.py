"""Classe de base des connecteurs de la marketplace des intégrations.

Un connecteur décrit un logiciel tiers (Pennylane, Mosyle, Datto RMM, UniFi…) : ses réglages
ordinaires (enregistrés en base, modifiables dans Réglages › Intégrations), ses secrets (collés dans un
champ masqué et chiffrés en base, ou posés comme secrets du serveur : integrations/secrets.py), un test
de connexion et des synchronisations.

Contrat pour écrire un connecteur (voir integrations/README.md) :

    # integrations_pennylane/connecteur.py
    from integrations.base import Champ, Connecteur, ErreurConnecteur, Secret, Synchro
    from integrations.registre import enregistrer

    @enregistrer
    class Pennylane(Connecteur):
        code = "pennylane"
        nom = "Pennylane"
        categorie = "Comptabilité"
        description = "Devis, factures et clients synchronisés avec la comptabilité."
        module = "commercial"
        champs = (Champ("url_api", "Adresse de l'API", defaut="https://app.pennylane.com/api/external/v2"),)
        secrets = (Secret("jeton", "Jeton d'API"),)  # écran, sinon INTEGRATION_PENNYLANE_JETON
        synchros = (Synchro("clients", "Clients", sens="entrant", intervalle=60),)

        def tester_connexion(self):
            moi = self.requete("GET", self.reglage("url_api") + "/me", jeton=self.secret("jeton"))
            return f"Connecté à {moi['company']['name']}."

        def synchroniser(self, action, journal):
            ...  # journal.cree(), journal.maj(), journal.ignore(), journal.erreur("…"), journal.note("…")
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from django.utils.translation import gettext as _, gettext_lazy


class ErreurConnecteur(Exception):
    """Erreur lisible par l'équipe : affichée telle quelle dans le PSA et dans le journal."""


class ErreurConfiguration(ErreurConnecteur):
    """Un réglage ou un secret obligatoire manque."""


TYPES_CHAMP = ("texte", "url", "nombre", "case", "choix", "email")
SENS = {"entrant": gettext_lazy("vers le PSA"), "sortant": gettext_lazy("vers le logiciel"), "deux": gettext_lazy("dans les deux sens")}


@dataclass(frozen=True)
class Champ:
    """Réglage ordinaire (non secret), enregistré en base, modifiable à l'écran."""
    code: str
    libelle: str
    aide: str = ""
    type: str = "texte"  # texte, url, nombre, case, choix, email
    obligatoire: bool = False
    defaut: object = None
    choix: tuple = field(default=())  # ((valeur, libellé), …) pour le type « choix »


@dataclass(frozen=True)
class Secret:
    """Clé ou mot de passe : saisi dans un champ masqué (chiffré en base, jamais réaffiché), sinon lu
    dans une variable d'environnement.

    Variable par défaut : INTEGRATION_<CODE CONNECTEUR>_<CODE SECRET>, ex. INTEGRATION_PENNYLANE_JETON.
    La valeur saisie à l'écran l'emporte. Valeur de référence : le coffre à secrets de l'exploitant.
    """
    code: str
    libelle: str
    aide: str = ""
    obligatoire: bool = True
    variable: str = ""  # pour forcer un autre nom de variable
    saisie: bool = True  # False : pas de champ sur l'écran commun (le connecteur a son propre écran de clés)


@dataclass(frozen=True)
class Synchro:
    """Une synchronisation proposée par le connecteur (bouton à l'écran et tâche planifiée)."""
    code: str
    libelle: str
    sens: str = "entrant"  # entrant (logiciel → PSA), sortant (PSA → logiciel), deux
    intervalle: int = 0  # minutes entre deux passages automatiques ; 0 = seulement à la demande
    description: str = ""


class Connecteur:
    # --- Identité (obligatoire : code, nom) -------------------------------------------------------
    code = ""            # minuscules, chiffres et _ ; sert d'adresse (/integrations/<code>/) et de clé en base
    nom = ""
    editeur = ""
    categorie = gettext_lazy("Autre")  # Comptabilité, Appareils Apple, Supervision, Réseau… (sous-titre de la carte)
    theme = None         # thématique de la Marketplace (integrations.themes) ; par défaut celle du module
    description = ""
    icone = "integration"  # nom d'icône du PSA (espace.templatetags.espace.ICONES)
    logo = ""            # chemin statique facultatif, ex. "integrations_pennylane/logo.svg"
    site = ""            # site de l'éditeur
    aide = ""            # texte affiché en tête de l'écran de configuration (où trouver la clé, etc.)

    @property
    def article(self):
        """Fiche pas à pas du centre d'aide (docs/, sans .md)."""
        return f"integrations/{self.code}"

    # --- Droits ---------------------------------------------------------------------------------
    # Module du PSA (droits.modules) dont les membres peuvent ouvrir les écrans du connecteur
    # (/integrations/<code>/…, panneau de la fiche client). La configuration reste réservée aux admins.
    module = None

    # --- Déclarations ---------------------------------------------------------------------------
    champs = ()
    secrets = ()
    synchros = ()

    # --- Extensions d'écran ---------------------------------------------------------------------
    urls = None            # module d'URL (ex. "integrations_pennylane.urls"), monté sous /integrations/<code>/
    menu = ()              # ((libellé, nom d'URL), …) : liens affichés sur l'écran du connecteur
    panneau_client = None  # gabarit inclus sur la fiche client quand le connecteur est actif
    volet_client = "infrastructure"  # onglet de la fiche client : "infrastructure" ou "commercial"
    panneau_ticket = None  # gabarit inclus dans la colonne de droite de la fiche ticket
    bloc_reglages = None   # gabarit inclus dans Réglages › Intégrations › <connecteur> (contexte : bloc)
    urls_reglages = None   # module d'URL réservé aux admins, monté sous /reglages/integrations/<code>/

    def __init__(self, integration=None):
        self._integration = integration

    def __repr__(self):
        return f"<Connecteur {self.code}>"

    # --- État et réglages -----------------------------------------------------------------------
    @property
    def integration(self):
        """Ligne en base (interrupteur, réglages, statut), créée au premier besoin."""
        if self._integration is None:
            from .models import Integration
            self._integration, _ = Integration.objects.get_or_create(code=self.code)
        return self._integration

    @property
    def actif(self):
        return self.integration.active

    def reglage(self, code, defaut=None):
        valeur = (self.integration.reglages or {}).get(code)
        if valeur in (None, ""):
            champ = next((c for c in self.champs if c.code == code), None)
            valeur = champ.defaut if champ and champ.defaut is not None else defaut
        return valeur

    @classmethod
    def variable_secret(cls, secret):
        return secret.variable or f"INTEGRATION_{cls.code}_{secret.code}".upper()

    @classmethod
    def fichier_coffre(cls, secret):
        return f"psa-{cls.code}-{secret.code}.txt".replace("_", "-")

    def secret(self, code):
        """Valeur du secret, lue à chaque appel : saisie à l'écran, sinon variable du serveur.

        Lève ErreurConfiguration si un secret obligatoire manque ou ne se déchiffre plus."""
        s = next((s for s in self.secrets if s.code == code), None)
        if s is None:
            raise KeyError((_("%(code)s ne déclare pas de secret « %(code2)s »") % {"code": self.code, "code2": code}))
        valeur, saisi = self._valeur_secret(s)
        if not valeur and s.obligatoire:
            if saisi:
                raise ErreurConfiguration(_("%(libelle)s : la valeur enregistrée ne se déchiffre plus (DJANGO_SECRET_KEY a changé). La coller à nouveau dans Réglages › Intégrations › %(nom)s.") % {"libelle": s.libelle, "nom": self.nom})
            raise ErreurConfiguration(_("%(libelle)s absent : à coller dans Réglages › Intégrations › %(nom)s, ou à déclarer dans la variable %(variable_secret)s du serveur.") % {"libelle": s.libelle, "nom": self.nom, "variable_secret": self.variable_secret(s)})
        return valeur

    def _valeur_secret(self, s):
        """(valeur, saisie à l'écran ?) ; la valeur de l'écran l'emporte sur la variable du serveur."""
        if s.saisie:
            from .secrets import lire
            valeur = lire(self, s.code)
            if valeur is not None:
                return valeur, True
        return self.secret_serveur(s), False

    def secret_serveur(self, s):
        return os.environ.get(self.variable_secret(s), "").strip()

    def oublier_acces(self):
        """Appelé juste avant qu'une clé change : oublier les jetons d'accès obtenus avec l'ancienne."""

    def contexte_reglages(self, request):
        """Contexte du gabarit bloc_reglages (variable « bloc »)."""
        return {}

    def secret_present(self, code):
        s = next(s for s in self.secrets if s.code == code)
        return bool(self._valeur_secret(s)[0])

    def manquants(self):
        """Libellés des réglages et secrets obligatoires absents : le connecteur ne peut pas s'activer."""
        manque = [c.libelle for c in self.champs
                  if c.obligatoire and c.type != "case" and self.reglage(c.code) in (None, "")]
        manque += [s.libelle for s in self.secrets if s.obligatoire and not self.secret_present(s.code)]
        return manque

    # --- À écrire par chaque connecteur ---------------------------------------------------------
    def tester_connexion(self):
        """Vérifie l'accès au logiciel. Renvoie un message (« Connecté à … ») ou lève ErreurConnecteur.

        Peut aussi renvoyer (ok, message) : (False, "…") vaut une erreur.
        """
        raise ErreurConnecteur(_("Ce connecteur ne sait pas encore tester sa connexion."))

    def synchroniser(self, action, journal):
        """Exécute la synchro `action` (code d'une Synchro). Compter avec journal.cree() / maj() / ignore() /
        erreur(message) / note(message). Lever ErreurConnecteur arrête la synchro et la marque en échec."""
        raise ErreurConnecteur(_("Ce connecteur ne propose pas de synchronisation."))

    def contexte_client(self, client, request):
        """Contexte du panneau de la fiche client (panneau_client). None : panneau masqué pour ce client."""
        return {}

    def contexte_ticket(self, ticket, request):
        """Contexte du panneau de la fiche ticket (panneau_ticket). None : panneau masqué pour ce ticket."""
        return {}

    def sur_evenement(self, nom, donnees):
        """Évènement du PSA (integrations.evenements) : ticket_cree, ticket_escalade… Ne rien faire par défaut."""

    # --- Outil : appel HTTP JSON ----------------------------------------------------------------
    def requete(self, methode, url, *, jeton=None, entetes=None, params=None, json_corps=None,
                donnees=None, auth_basique=None, timeout=20, brut=False):
        """Appel HTTP (bibliothèque standard), réponse JSON décodée. Erreurs traduites en ErreurConnecteur.

        jeton : envoyé en « Authorization: Bearer ». auth_basique : (identifiant, mot de passe).
        donnees : dict envoyé en formulaire (application/x-www-form-urlencoded). brut=True : octets bruts.
        """
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, doseq=True)
        tetes = {"Accept": "application/json", "User-Agent": "Zapram-PSA"}
        corps = None
        if json_corps is not None:
            corps = json.dumps(json_corps).encode()
            tetes["Content-Type"] = "application/json"
        elif donnees is not None:
            corps = urllib.parse.urlencode(donnees).encode()
            tetes["Content-Type"] = "application/x-www-form-urlencoded"
        if jeton:
            tetes["Authorization"] = f"Bearer {jeton}"
        if auth_basique:
            import base64
            paire = base64.b64encode(f"{auth_basique[0]}:{auth_basique[1]}".encode()).decode()
            tetes["Authorization"] = f"Basic {paire}"
        tetes.update(entetes or {})
        demande = urllib.request.Request(url, data=corps, method=methode.upper(), headers=tetes)
        try:
            with urllib.request.urlopen(demande, timeout=timeout) as reponse:
                contenu = reponse.read()
        except urllib.error.HTTPError as e:
            detail = _nettoyer(e.read().decode(errors="replace"))
            if e.code in (401, 403):
                raise ErreurConnecteur((_("%(nom)s refuse l'accès (%(code)s) : clé ou droits à vérifier. %(detail)s") % {"nom": self.nom, "code": e.code, "detail": detail}).strip()) from e
            if e.code == 429:
                raise ErreurConnecteur((_("%(nom)s limite le nombre d'appels (429). Réessayer plus tard.") % {"nom": self.nom})) from e
            raise ErreurConnecteur((_("%(nom)s a répondu %(code)s. %(detail)s") % {"nom": self.nom, "code": e.code, "detail": detail}).strip()) from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raison = getattr(e, "reason", e)
            raise ErreurConnecteur((_("%(nom)s ne répond pas (%(raison)s).") % {"nom": self.nom, "raison": raison})) from e
        if brut:
            return contenu
        if not contenu:
            return {}
        try:
            return json.loads(contenu)
        except ValueError as e:
            raise ErreurConnecteur((_("%(nom)s a renvoyé une réponse illisible (pas du JSON).") % {"nom": self.nom})) from e


def _nettoyer(texte, longueur=300):
    """Extrait court d'un message d'erreur, sans balises HTML."""
    texte = re.sub(r"<[^>]+>", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()[:longueur]
