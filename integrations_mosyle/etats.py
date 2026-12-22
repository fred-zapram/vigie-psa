"""Ce qu'affiche « Clés API des clients » : une ligne par client, à partir de ce que le PSA a gardé."""
from django.db.models import Count
from django.utils.translation import gettext as _

from . import cles
from .models import CleMosyle, LienMosyle

FAMILLES = ("connectes", "a_tester", "a_corriger", "sans_cle", "societe")


def _etat(cle, lien):
    """(famille, genre de pastille, texte)."""
    E = CleMosyle.Etat
    dedie = lien is not None and lien.mode == LienMosyle.Mode.DEDIE
    if cle is None:
        if lien is not None and not dedie:
            return "societe", "neutre", _("Compte de la société")
        return "sans_cle", "neutre", _("Jamais vérifiée")
    if cle.etat == E.PRETE:
        if cle.test == "ok":
            return "connectes", "ok", _("Connexion réussie")
        if cle.test == "erreur":
            return "a_corriger", "alerte", _("Échec du test")
        return "a_tester", "info", _("Prête, à tester")
    if lien is not None and not dedie:
        return "societe", "neutre", _("Compte de la société")
    if cle.etat in (E.SANS_COFFRE, E.ABSENTE) and not dedie:
        return "sans_cle", "neutre", cle.get_etat_display()
    return "a_corriger", "alerte" if cle.etat == E.ILLISIBLE else "attention", cle.get_etat_display()


def lignes():
    resultat = []
    for client in cles.clients_suivis().annotate(nb_mosyle=Count("appareils_mosyle")):
        cle, lien = getattr(client, "cle_mosyle", None), getattr(client, "lien_mosyle", None)
        famille, ton, texte = _etat(cle, lien)
        choisi = (lien.element_1password if lien else "").strip()
        resultat.append({
            "client": client, "cle": cle, "lien": lien, "famille": famille, "ton": ton, "etat": texte,
            "prete": cle is not None and cle.etat == CleMosyle.Etat.PRETE,
            "coffre": cle.coffre if cle else cles.nom_du_coffre(client),
            "element": cle.element if cle else (choisi or cles.titre_attendu(client))})
    return resultat


def compter(toutes):
    comptes = {f: 0 for f in FAMILLES}
    for l in toutes:
        comptes[l["famille"]] += 1
    return {"tous": len(toutes), **comptes}
