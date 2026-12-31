"""Page « Réglages » : les écrans d'administration, rangés en chapitres.

La barre latérale n'a qu'une entrée « Réglages » ; un nouvel écran de réglage = une ligne dans CHAPITRES.
Toute l'adresse /reglages/ est réservée aux administrateurs (droits.middleware), la page comme ses écrans.
"""
from dataclasses import dataclass

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext


@dataclass(frozen=True)
class Ecran:
    route: str  # nom d'URL
    icone: str
    nom: str
    description: str


CHAPITRES = (
    ("equipe", gettext_lazy("Équipe et accès"), (
        Ecran("utilisateurs", "utilisateurs", gettext_lazy("Utilisateurs"),
              gettext_lazy("Qui se connecte, ses groupes, sa double authentification.")),
        Ecran("droits", "droits", gettext_lazy("Droits d'accès"),
              gettext_lazy("Quels modules s'ouvrent à quels groupes.")),
    )),
    ("messages", gettext_lazy("Tickets et e-mails"), (
        Ecran("reglages_categories", "categorie", gettext_lazy("Catégories de tickets"),
              gettext_lazy("La liste proposée pour classer les demandes, sur deux niveaux.")),
        Ecran("boites_envoi", "mail", gettext_lazy("Boîtes d'envoi"),
              gettext_lazy("Qui envoie devis, factures et relances, et avec quelle signature.")),
    )),
    ("modeles", gettext_lazy("Modèles de rédaction"), (
        Ecran("document_modeles", "projet", gettext_lazy("Documents de projet"),
              gettext_lazy("Plans types et textes d'exemple des études, propositions et audits.")),
        Ecran("doc_modeles", "documentation", gettext_lazy("Documentation permanente"),
              gettext_lazy("Plans types et contenus types proposés pour chaque client.")),
    )),
    ("donnees", gettext_lazy("Connexions et données"), (
        Ecran("integrations", "integration", gettext_lazy("Intégrations"),
              gettext_lazy("Les logiciels branchés à Vigie PSA et leurs clés.")),
        Ecran("importation", "importer", gettext_lazy("Importation"),
              gettext_lazy("Reprendre clients, contacts et articles depuis un fichier CSV.")),
    )),
    ("logiciel", gettext_lazy("Logiciel"), (
        Ecran("installation", "reglages", gettext_lazy("Installation"),
              gettext_lazy("Société, logo et couleurs, agenda, fichiers, modules facultatifs.")),
        Ecran("mises_a_jour", "actualiser", gettext_lazy("Mises à jour"),
              gettext_lazy("Chercher une nouvelle version, lire ses nouveautés, programmer son installation.")),
        Ecran("admin:index", "tableau", gettext_lazy("Administration"),
              gettext_lazy("Délais de réponse, réponses types, étapes du pipeline, journaux et toutes les données.")),
    )),
)


def _nb_modeles(classe):
    n = classe.objects.filter(actif=True).count()
    return ngettext("%(n)s modèle proposé", "%(n)s modèles proposés", n) % {"n": n}


def _etats():
    """{route: (ton, texte)} : ce qu'il est utile de savoir avant d'ouvrir l'écran. Ton vide = simple mention."""
    from config.version import VERSION
    from documentation.models import ModeleDocumentation
    from documents_projet.models import ModeleDocument
    from installation.views import a_reprendre
    from integrations.models import Integration
    from integrations.registre import classes
    from mises_a_jour.context_processors import version_disponible

    comptes = User.objects.filter(is_staff=True, is_active=True).count()
    branches = Integration.objects.filter(active=True, code__in=[c.code for c in classes()]).count()
    etats = {
        "document_modeles": ("", _nb_modeles(ModeleDocument)),
        "doc_modeles": ("", _nb_modeles(ModeleDocumentation)),
        "utilisateurs": ("", ngettext("%(n)s compte", "%(n)s comptes", comptes) % {"n": comptes}),
        "integrations": ("", ngettext("%(n)s activée", "%(n)s activées", branches) % {"n": branches}),
        "mises_a_jour": ("", _("Version %(v)s") % {"v": VERSION}),
    }
    if a_reprendre():
        etats["installation"] = ("attention", _("À terminer"))
    nouvelle = version_disponible()
    if nouvelle:
        etats["mises_a_jour"] = ("info", _("Version %(v)s disponible") % {"v": nouvelle})
    return etats


def chapitres():
    """[(code, titre, [écran…])] prêts pour le gabarit : adresse et état de chaque écran."""
    etats = _etats()
    return [(code, titre, [
        {"url": reverse(e.route), "icone": e.icone, "nom": e.nom, "description": e.description,
         "etat": etats.get(e.route)} for e in ecrans]) for code, titre, ecrans in CHAPITRES]
