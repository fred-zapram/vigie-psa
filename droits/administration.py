"""Accueil de l'administration (/admin/) : ce qui se règle là d'abord, puis les journaux, puis toutes les données.

Les listes et les fiches restent celles de Django, habillées comme le reste du logiciel
(templates/admin/base_site.html, static/zapram/administration.css).
"""
from django.contrib import admin
from django.shortcuts import render
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from .modules import option_active
from .views import administrateur

# (titre, [(modèle, icône, nom affiché ou "", description)])
CHAPITRES = (
    ("support", _("Support"), (
        ("support.politiquesla", "relances", _("Délais de réponse (SLA)"),
         _("Première réponse et résolution, selon la priorité et le type de client.")),
        ("support.reponsetype", "copie", "", _("Les textes prêts à insérer dans une réponse.")),
        ("support.regleautomatique", "actualiser", "",
         _("Priorité, catégorie ou personne posées à l'arrivée d'un ticket.")),
        ("support.categoriearticle", "aide", "", _("Le classement des articles de la base de connaissances.")),
    )),
    ("ventes", _("Ventes et stock"), (
        ("commercial.etape", "pipeline", "", _("Leur nom, leur ordre et leur probabilité.")),
        ("catalogue.categoriecarbone", "rapports", "",
         _("Les facteurs d'émission utilisés sans valeur du fabricant.")),
        ("achats.entrepot", "stock", "", _("Où le matériel est rangé, et l'entrepôt par défaut.")),
        ("achats.reglagestock", "produits", _("Seuils de stock"),
         _("Stock minimum, emplacement et suivi par numéro de série.")),
    )),
    ("journaux", _("Journaux"), (
        ("comptes.evenementconnexion", "cadenas", "", _("Connexions réussies ou refusées, avec l'adresse IP.")),
        ("documentation.accessecret", "documentation", "", _("Qui a ouvert quel secret d'un client, et quand.")),
        ("envois.envoi", "mail", "", _("Les devis, factures et relances partis par e-mail.")),
        ("importation.importation", "importer", "", _("Les fichiers CSV déjà repris.")),
        ("droits.synchronisation", "droits", _("Synchronisations des groupes"),
         _("Les relectures des groupes chez le fournisseur d'identité.")),
    )),
)

# Toutes les autres données, par domaine. Une application absente d'ici tombe dans « Autres » : rien ne disparaît.
DOMAINES = (
    (_("Relation client"), ("clients",)),
    (_("Commerce"), ("commercial", "annexes", "commandes", "facturation")),
    (_("Support"), ("support", "chrono")),
    (_("Projets et documentation"), ("projets", "documentation", "documents_projet")),
    (_("Parc des clients"), ("parc", "integrations_mosyle")),
    (_("Produits, achats et stock"), ("catalogue", "achats")),
    (_("Comptes"), ("auth", "comptes", "langues")),
    (_("Logiciel"), ("installation", "importation")),
)
NOMS = {"annexes.propositioncommerciale": _("Propositions commerciales")}  # pluriel que Django devine mal
OPTIONS = {"achats": "achats_stock"}  # application visible seulement si l'option d'installation est active


def _modeles(request):
    """{« app.modele » : (modèle, adresse de la liste)} pour ce que ce compte peut ouvrir."""
    trouves = {}
    for app in admin.site.get_app_list(request):
        option = OPTIONS.get(app["app_label"])
        if option and not option_active(option):
            continue
        for m in app["models"]:
            if m["admin_url"]:
                trouves[m["model"]._meta.label_lower] = (m["model"], m["admin_url"])
    return trouves


def nom_de(modele):
    return capfirst(NOMS.get(modele._meta.label_lower) or modele._meta.verbose_name_plural)


def chapitres_et_donnees(request):
    restants = _modeles(request)
    chapitres = []
    for code, titre, lignes in CHAPITRES:
        ecrans = []
        for label, icone, nom, description in lignes:
            if label in restants:
                modele, url = restants.pop(label)
                ecrans.append({"url": url, "icone": icone, "nom": nom or nom_de(modele), "description": description,
                               "etat": ("", modele._default_manager.count())})
        if ecrans:
            chapitres.append((code, titre, ecrans))
    donnees = []
    for titre, apps in DOMAINES:
        liens = [(nom_de(m), url) for label, (m, url) in restants.items() if m._meta.app_label in apps]
        restants = {label: v for label, v in restants.items() if v[0]._meta.app_label not in apps}
        if liens:
            donnees.append((titre, sorted(liens)))
    if restants:
        donnees.append((_("Autres"), sorted((nom_de(m), url) for m, url in restants.values())))
    return chapitres, donnees


@administrateur
def accueil(request):
    chapitres, donnees = chapitres_et_donnees(request)
    return render(request, "droits/administration.html", {"chapitres": chapitres, "donnees": donnees})
