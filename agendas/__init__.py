"""Agenda de l'entreprise, choisi dans l'assistant d'installation (étape « Agenda et rendez-vous »).

Le planning des projets écrit les tâches et projets de chacun dans l'agenda que l'entreprise a
connecté :

    nextcloud     Nextcloud Agenda (CalDAV), compte de service NEXTCLOUD_*
    infomaniak    Infomaniak Calendar (CalDAV), compte de service AGENDA_CALDAV_*
    caldav        autre serveur CalDAV (SOGo, Radicale, Baïkal, iCloud…), AGENDA_CALDAV_*
    microsoft365  Microsoft 365 / Outlook (Microsoft Graph, application Entra ID), AGENDA_M365_*
    google        Google Agenda (compte de service avec délégation à l'échelle du domaine), AGENDA_GOOGLE_*

Chaque fournisseur sait : préparer l'agenda « Planning » d'une personne (le créer, et le partager
quand il le faut), écrire un événement, l'effacer. Ajouter un fournisseur : une classe dans
``agendas/fournisseurs.py`` et une ligne dans FOURNISSEURS.
"""
from dataclasses import dataclass
from datetime import date, datetime


class AgendaIndisponible(Exception):
    pass


@dataclass(frozen=True)
class Evenement:
    """Événement neutre, rendu par chaque fournisseur dans son format (iCalendar, Graph, Google)."""
    uid: str
    titre: str
    description: str
    debut: object          # date (journée entière) ou datetime aware
    fin: object            # date de fin INCLUSE (journée) ou datetime aware
    disponible: bool = True  # « disponible » ne bloque pas les créneaux de rendez-vous
    url: str = ""
    lieu: str = ""           # adresse ou lien (rendez-vous d'intervention)

    @property
    def journee(self):
        return isinstance(self.debut, date) and not isinstance(self.debut, datetime)

    def empreinte(self):
        import hashlib
        brut = "\x1f".join(str(x) for x in (self.uid, self.titre, self.description, self.debut, self.fin,
                                            self.disponible, self.url) + ((self.lieu,) if self.lieu else ()))
        return hashlib.sha256(brut.encode()).hexdigest()


def code_choisi():
    """Code de l'agenda choisi dans l'assistant (ou deviné de l'environnement), "" s'il n'y en a pas."""
    from installation.technos import choix
    code = choix("agenda")
    return code if code in FOURNISSEURS else ""


def fournisseur(code=None):
    """Le fournisseur d'agenda de l'entreprise, ou None."""
    from .fournisseurs import FOURNISSEURS as CLASSES
    code = code_choisi() if code is None else code
    classe = CLASSES.get(code)
    return classe() if classe else None


def actif():
    f = fournisseur()
    return bool(f and f.configure())


FOURNISSEURS = ("nextcloud", "infomaniak", "caldav", "microsoft365", "google")
