"""Suite d'une vente : ce qu'une affaire gagnée demande de créer, d'après la nature des lignes du devis.

- lignes mensuelles et forfaits d'assistance à distance → un contrat ;
- matériel et licences vendus une fois → une commande (le bon de commande, créé à l'acceptation) ;
- prestations ponctuelles → un projet, un seul par devis.
"""
from dataclasses import dataclass
from urllib.parse import urlencode

from django.urls import reverse
from django.utils.translation import gettext as _

from .models import Proposition


@dataclass
class Suite:
    code: str
    icone: str
    titre: str
    detail: str
    url: str = ""
    bouton: str = ""
    fait: bool = False
    envoi: bool = False  # le bouton envoie un formulaire (POST) au lieu d'ouvrir une page


def _resume(lignes):
    noms = [l.libelle for l in lignes[:2]]
    if len(lignes) > 2:
        noms.append(_("+ %(n)s autres") % {"n": len(lignes) - 2} if len(lignes) > 3 else lignes[2].libelle)
    return " · ".join(noms)


def _sous_contrat(ligne):
    """Abonnement ou forfait d'assistance à distance : la vente se suit par un contrat."""
    return ligne.recurrent or bool(ligne.article_id and ligne.article.heures_distance)


def _contrat(o, lignes):
    adresse = reverse("affaire", args=[o.pk])
    url = f"{reverse('contrat_nouveau')}?{urlencode({'opportunite': o.pk, 'suivant': adresse})}"
    contrat = o.client.contrats.filter(debut__gte=o.cree_le.date()).first()
    if contrat:
        return Suite("contrat", "contrats", _("Contrat"), contrat.intitule or contrat.get_type_display(),
                     reverse("contrat_modifier", args=[contrat.pk]), _("Ouvrir"), fait=True)
    return Suite("contrat", "contrats", _("Contrat"),
                 _resume(lignes) if lignes else _("Abonnement mensuel de l'affaire"), url,
                 _("Créer le contrat pré-rempli"))


def _commande(bc, lignes):
    a_faire = bc.statut == bc.Statut.BROUILLON or bool(bc.lignes_a_commander)
    return Suite("commande", "bon_commande", _("Commande"), f"{bc.numero} · {_resume(lignes)}",
                 reverse("bon_commande", args=[bc.pk]), _("Vérifier et commander") if a_faire else _("Ouvrir"),
                 fait=not a_faire)


def _projet(bc, lignes):
    projet = bc.projets.exclude(statut="annule").first()
    if projet:
        return Suite("projet", "projet", _("Projet"), f"{projet.numero} · {projet.nom}",
                     reverse("projet", args=[projet.pk]), _("Ouvrir"), fait=True)
    return Suite("projet", "projet", _("Projet"), _resume(lignes),
                 f"{reverse('projet_nouveau')}?{urlencode({'bc': bc.pk})}", _("Créer le projet"))


def suites_de_vente(o, modules):
    """Liste de Suite pour l'affaire gagnée, limitée aux modules ouverts à la personne."""
    devis = o.propositions.filter(statut=Proposition.Statut.ACCEPTEE).order_by("-version", "-pk").first()
    if devis is None:  # gagnée à la main, sans devis accepté : on ne connaît que les montants
        return [_contrat(o, [])] if o.montant_mensuel else []
    bc = getattr(devis, "bon_commande", None)
    if bc is None:
        contrat = [l for l in devis.lignes.select_related("article") if _sous_contrat(l)]
        suites = [_contrat(o, contrat)] if contrat else []
        if "commandes" in modules and devis.total_ponctuel:
            suites.append(Suite("commande", "bon_commande", _("Commande"), devis.objet or devis.numero,
                                reverse("bon_commande_depuis_devis", args=[devis.pk]),
                                _("Créer le bon de commande"), envoi=True))
        return suites
    lignes = list(bc.lignes.select_related("article"))
    sous_contrat = [l for l in lignes if _sous_contrat(l)]
    materiel = [l for l in lignes if not l.recurrent and l.type == l.Type.PRODUIT]
    prestations = [l for l in lignes if not _sous_contrat(l) and l.type in (l.Type.SERVICE, l.Type.INTERVENTION)]
    suites = []
    if sous_contrat:
        suites.append(_contrat(o, sous_contrat))
    if materiel and "commandes" in modules:
        suites.append(_commande(bc, materiel))
    if prestations and "projet" in modules:
        suites.append(_projet(bc, prestations))
    return suites
