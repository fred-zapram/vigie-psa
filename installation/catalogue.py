"""Ce que l'assistant d'installation propose : étapes, technologies à connecter et options.

Chaque installation choisit ses briques (fournisseur d'identité, proxy, agenda, serveur de
fichiers…). Le choix est rangé en base (installation.models.Installation) ; les secrets, eux,
restent dans l'environnement comme partout dans le PSA. Ajouter une technologie = ajouter une
ligne `Choix` à la question concernée ; ajouter une option = une ligne `Option`.

`statut` d'un choix :
- « disponible » : le PSA sait déjà s'en servir (variables à déclarer indiquées) ;
- « prevu » : choix enregistré, connecteur en préparation (l'écran le dit clairement).
"""
from dataclasses import dataclass, field

from django.conf import settings
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Choix:
    code: str
    nom: str
    statut: str = "disponible"  # disponible | prevu
    aide: str = ""
    variables: tuple = ()  # variables d'environnement à déclarer (secrets compris)
    article: str = ""  # guide du centre d'aide (chemin dans docs/, sans .md) ; à défaut, celui de la question
    ancre: str = ""
    disponible_si: object = None  # fonction (code) -> bool : le connecteur est-il livré dans cette version ?

    @property
    def prevu(self):
        if self.statut == "prevu" and self.disponible_si:
            return not self.disponible_si(self.code)
        return self.statut == "prevu"


@dataclass(frozen=True)
class Question:
    code: str  # clé dans Installation.technos
    titre: str
    aide: str
    choix: tuple
    detecter: object = None  # fonction () -> code déjà configuré dans l'environnement, ou ""
    article: str = ""  # guide du centre d'aide pour cette question
    bulle: str = ""  # explication dépliée par le « i » à côté du titre

    def par_code(self, code):
        return next((c for c in self.choix if c.code == code), None)

    def detecte(self):
        return (self.detecter() or "") if self.detecter else ""


@dataclass(frozen=True)
class Option:
    code: str  # code de PSA_OPTIONS
    nom: str
    description: str
    requiert: tuple = ()


@dataclass(frozen=True)
class Etape:
    code: str
    titre: str
    description: str
    questions: tuple = field(default=())
    article: str = ""  # guide du centre d'aide pour cette étape
    bulle: str = ""  # explication dépliée par le « i » à côté du titre


def _oidc():
    if not settings.OIDC_ACTIVE:
        return ""
    autorisation = getattr(settings, "OIDC_OP_AUTHORIZATION_ENDPOINT", "")
    if "/application/o/" in autorisation:
        return "authentik"
    if "/protocol/openid-connect/" in autorisation:
        return "keycloak"
    if "login.microsoftonline.com" in autorisation:
        return "entra_id"
    if "accounts.google.com" in autorisation:
        return "google"
    return "autre_oidc"


def _fournisseur_fichiers(code):
    """Le paquet `fichiers` (serveurs de fichiers) sait-il servir ce fournisseur ?"""
    try:
        from fichiers import FOURNISSEURS
    except ImportError:
        return False
    return code in FOURNISSEURS


def _fichiers():
    return "nextcloud" if getattr(settings, "NEXTCLOUD_URL", "") else ""


def _rdv():
    return "caldiy" if getattr(settings, "CALDIY_URL", "") else ""


def _agenda():
    if getattr(settings, "AGENDA_M365_CLIENT_ID", ""):
        return "microsoft365"
    if getattr(settings, "AGENDA_GOOGLE_CLE_JSON", ""):
        return "google"
    if getattr(settings, "AGENDA_CALDAV_UTILISATEUR", ""):
        return "caldav" if getattr(settings, "AGENDA_CALDAV_URL", "") else "infomaniak"
    return "nextcloud" if getattr(settings, "NEXTCLOUD_URL", "") and getattr(settings, "NEXTCLOUD_AGENDA", "") else ""


_OIDC = ("OIDC_RP_CLIENT_ID", "OIDC_RP_CLIENT_SECRET")
_OIDC_OP = _OIDC + ("OIDC_OP_AUTHORIZATION_ENDPOINT", "OIDC_OP_TOKEN_ENDPOINT", "OIDC_OP_USER_ENDPOINT",
                    "OIDC_OP_JWKS_ENDPOINT", "OIDC_OP_LOGOUT_ENDPOINT")
_HOTES = ("DJANGO_ALLOWED_HOSTS",)

IDENTITE = Question(
    "identite", _("Fournisseur d'identité"),
    _("Qui authentifie l'équipe (connexion unique et groupes) ? Sans fournisseur, les comptes sont créés "
    "dans l'administration du PSA."),
    (
        Choix("authentik", "Authentik", aide=_("Application OAuth2/OpenID du PSA dans Authentik."),
              variables=_OIDC + ("OIDC_AUTHENTIK_URL",), ancre="authentik-recommande"),
        Choix("keycloak", "Keycloak", aide=_("Client OpenID Connect confidentiel dans le royaume de l'équipe."),
              variables=_OIDC_OP, ancre="keycloak"),
        Choix("entra_id", "Microsoft Entra ID", aide=_("Inscription d'application avec revendication « groups »."),
              variables=_OIDC_OP, ancre="microsoft-entra-id"),
        Choix("google", "Google Workspace", variables=_OIDC_OP),
        Choix("autre_oidc", _("Autre fournisseur OpenID Connect"), variables=_OIDC_OP),
        Choix("aucun", _("Aucun : comptes locaux du PSA"),
              aide=_("Chacun a un mot de passe et une double authentification propres au PSA. Le plus simple "
                     "pour démarrer ; un fournisseur se branche plus tard sans rien perdre."),
              article="connexion-locale"),
    ),
    detecter=_oidc, article="identite",
    bulle=_("Un fournisseur d'identité est le service où l'équipe a déjà ses comptes (Authentik, Microsoft 365, "
            "Google…). Une fois branché, on se connecte au PSA avec ce compte et les droits suivent ses groupes. "
            "Sans fournisseur, le PSA gère lui-même les comptes, avec mot de passe et double authentification."),
)

PROXY = Question(
    "proxy", _("Proxy inverse"),
    _("Ce qui reçoit le HTTPS devant le PSA. Il doit transmettre X-Forwarded-Proto et le nom d'hôte d'origine."),
    (
        Choix("caddy", _("Caddy (fourni avec le PSA)"), aide=_("conteneur/Caddyfile : certificats automatiques."),
              variables=_HOTES),
        Choix("traefik", "Traefik", variables=_HOTES),
        Choix("nginx", "Nginx", variables=_HOTES),
        Choix("nginx_proxy_manager", _("Nginx Proxy Manager"), variables=_HOTES),
        Choix("haproxy", "HAProxy", variables=_HOTES),
        Choix("autre", _("Autre (Coolify, pare-feu, répartiteur…)"), variables=_HOTES),
    ),
    article="reglages/proxy",
    bulle=_("Le proxy reçoit les visiteurs en HTTPS, présente le certificat, puis transmet au PSA. Si vous n'en "
            "avez pas encore, prenez Caddy : il est fourni avec le PSA et obtient ses certificats tout seul. "
            "Ce choix sert de repère : il ne change rien au fonctionnement."),
)

RDV = Question(
    "rdv", _("Prise de rendez-vous"),
    _("Les clients réservent un créneau d'intervention ou un rendez-vous commercial."),
    (
        Choix("caldiy", "Cal.diy", variables=("CALDIY_URL", "CALDIY_TYPE_RDV", "CALDIY_WEBHOOK_SECRET"),
              ancre="prise-de-rendez-vous-par-les-clients-cal-diy"),
        Choix("calendly", "Calendly", statut="prevu"),
        Choix("microsoft_bookings", "Microsoft Bookings", statut="prevu"),
        Choix("aucun", _("Aucune")),
    ),
    detecter=_rdv, article="reglages/agenda-et-rendez-vous",
    bulle=_("Facultatif. Avec un outil de prise de rendez-vous, un bon de commande peut envoyer au client un lien "
            "pour réserver lui-même son créneau ; la réservation revient dans le PSA. Sans outil, vous planifiez "
            "les interventions vous-même."),
)

AGENDA = Question(
    "agenda", _("Agenda de l'entreprise"),
    _("L'agenda que l'entreprise utilise : le planning des projets y écrit les tâches et projets de chacun "
      "(Projets › Planning › Mon agenda), et les interventions des bons de commande y vont dans l'agenda de "
      "l'intervenant choisi (à défaut, AGENDA_RDV)."),
    (
        Choix("nextcloud", _("Nextcloud Agenda"), aide=_("Le compte de service crée l'agenda « Planning » de "
                                                         "chacun et le lui partage."),
              variables=("NEXTCLOUD_URL", "NEXTCLOUD_UTILISATEUR", "NEXTCLOUD_MOT_DE_PASSE", "NEXTCLOUD_AGENDA"), ancre="mise-en-place-pas-a-pas-nextcloud"),
        Choix("infomaniak", "Infomaniak Calendar", aide=_("Compte de service Infomaniak (mot de passe "
                                                          "d'application) ; chacun lui partage un agenda en "
                                                          "écriture."),
              variables=("AGENDA_CALDAV_UTILISATEUR", "AGENDA_CALDAV_MOT_DE_PASSE"), ancre="mise-en-place-pas-a-pas-infomaniak-calendar"),
        Choix("microsoft365", "Microsoft 365 (Outlook)", aide=_("Application Entra ID, permission "
                                                                "d'application Calendars.ReadWrite "
                                                                "(consentement administrateur)."),
              variables=("AGENDA_M365_LOCATAIRE", "AGENDA_M365_CLIENT_ID", "AGENDA_M365_SECRET"), ancre="mise-en-place-pas-a-pas-microsoft-365"),
        Choix("google", _("Google Agenda"), aide=_("Compte de service avec délégation à l'échelle du domaine, "
                                                   "portée https://www.googleapis.com/auth/calendar."),
              variables=("AGENDA_GOOGLE_CLE_JSON",), ancre="mise-en-place-pas-a-pas-google-agenda"),
        Choix("caldav", _("Autre serveur CalDAV"), aide=_("SOGo, Radicale, Baïkal… : compte de service et "
                                                         "agendas partagés en écriture."),
              variables=("AGENDA_CALDAV_URL", "AGENDA_CALDAV_UTILISATEUR", "AGENDA_CALDAV_MOT_DE_PASSE")),
        Choix("aucun", _("Aucun")),
    ),
    detecter=_agenda, article="reglages/agenda-et-rendez-vous",
    bulle=_("Facultatif. Le PSA n'enregistre aucun mot de passe personnel : il passe par un compte de service, à "
            "qui chacun donne le droit d'écrire dans son agenda. Sans agenda, les interventions se planifient "
            "quand même dans le PSA, sans apparaître ailleurs."),
)

FICHIERS = Question(
    "fichiers", _("Serveur de fichiers"),
    _("Où sont rangés les dossiers des clients (documents, rapports, devis signés)."),
    (
        Choix("nextcloud", "Nextcloud", variables=("NEXTCLOUD_URL", "NEXTCLOUD_UTILISATEUR", "NEXTCLOUD_MOT_DE_PASSE",
                                                  "NEXTCLOUD_RACINE_CLIENTS"), ancre="exemple-complet-nextcloud"),
        Choix("kdrive", "Infomaniak kDrive", statut="prevu", disponible_si=_fournisseur_fichiers,
              variables=("KDRIVE_ID", "KDRIVE_UTILISATEUR", "KDRIVE_MOT_DE_PASSE")),
        Choix("dropbox", "Dropbox", statut="prevu", disponible_si=_fournisseur_fichiers,
              variables=("DROPBOX_CLE_APP", "DROPBOX_SECRET_APP", "DROPBOX_JETON_RENOUVELLEMENT")),
        Choix("smb", "NAS Synology (SMB)", statut="prevu", disponible_si=_fournisseur_fichiers,
              variables=("SMB_SERVEUR", "SMB_PARTAGE", "SMB_UTILISATEUR", "SMB_MOT_DE_PASSE"), ancre="exemple-complet-nas-en-smb"),
        Choix("google_drive", "Google Drive", statut="prevu", disponible_si=_fournisseur_fichiers,
              variables=("GOOGLE_DRIVE_ID", "GOOGLE_DRIVE_CLE_JSON")),
        Choix("onedrive", "OneDrive / SharePoint", statut="prevu", disponible_si=_fournisseur_fichiers,
              aide=_("Plus ONEDRIVE_UTILISATEUR (OneDrive) ou ONEDRIVE_LECTEUR (SharePoint)."),
              variables=("ONEDRIVE_LOCATAIRE", "ONEDRIVE_CLIENT_ID", "ONEDRIVE_SECRET_CLIENT")),
        Choix("aucun", _("Aucun")),
    ),
    detecter=_fichiers, article="reglages/fichiers",
    bulle=_("Facultatif. Sans serveur de fichiers, les pièces jointes, annexes et PDF sont gardés sur le serveur "
            "du PSA : c'est suffisant pour démarrer. Avec un serveur, l'équipe retrouve le dossier de chaque "
            "client dans son outil habituel. Un seul serveur par installation."),
)

QUESTIONS = {q.code: q for q in (IDENTITE, PROXY, RDV, AGENDA, FICHIERS)}

OPTIONS = (
    Option("contrats_recurrents", _("Contrats récurrents"),
           _("Périodicités, engagement, lignes et arrondis par contrat, échéances facturées.")),
    Option("controle_parc", _("Facturation contrôlée par le parc"),
           _("Ne facture que les contrats dont les quantités correspondent au parc remonté (Datto, Mosyle…) "
           "et alerte sur les écarts."), requiert=("contrats_recurrents",)),
    Option("achats_stock", _("Achats et stock"), _("Commandes fournisseurs, réceptions et stock.")),
    Option("pennylane", _("Finance Pennylane"),
           _("Trésorerie, factures fournisseurs, mandats de prélèvement, alerte impayés et export FEC "
           "(le connecteur Pennylane de base n'en a pas besoin).")),
    Option("reprise_dolibarr", _("Reprise d'un Dolibarr"),
           _("Commande dolibarr_reprendre : articles, clients, contacts, contrats et parc d'un Dolibarr.")),
)
OPTIONS_PAR_CODE = {o.code: o for o in OPTIONS}

ETAPES = (
    Etape("societe", _("Société"), _("La langue de l'interface et des documents, le nom affiché dans l'interface, "
                                "les e-mails, les devis et le portail client, et la devise des prix."),
          article="reglages/societe-et-charte",
          bulle=_("Tout se règle ici, à l'écran, et se change quand vous voulez. Choisissez la devise avant de "
                  "saisir votre catalogue. Chaque personne pourra ensuite choisir sa propre langue d'affichage.")),
    Etape("charte", _("Charte graphique"), _("Couleurs et logos de la société."),
          article="reglages/societe-et-charte",
          bulle=_("Rien n'est obligatoire : sans logo, le PSA affiche le nom de la société ; sans couleur, celles "
                  "du thème. Préférez des logos en SVG, nets à toutes les tailles.")),
    Etape("identite", _("Identité"), _("Connexion de l'équipe."), (IDENTITE,), article="identite"),
    Etape("proxy", _("Proxy"), _("Accès HTTPS au PSA."), (PROXY,), article="reglages/proxy"),
    Etape("agenda", _("Agenda et rendez-vous"), _("Prise de rendez-vous des clients et agenda de l'équipe."), (RDV, AGENDA),
          article="reglages/agenda-et-rendez-vous"),
    Etape("fichiers", _("Fichiers"), _("Dossiers des clients."), (FICHIERS,), article="reglages/fichiers"),
    Etape("options", _("Options"), _("Modules facultatifs à activer pour cette installation."),
          article="reglages/options",
          bulle=_("Une option ajoute des écrans ; décochée, ils n'existent pas. Dans le doute, laissez décoché : "
                  "une option s'active plus tard sans rien perdre.")),
)
ETAPES_PAR_CODE = {e.code: e for e in ETAPES}


def etape_suivante(code):
    codes = [e.code for e in ETAPES]
    i = codes.index(code)
    return ETAPES[i + 1] if i + 1 < len(ETAPES) else None
