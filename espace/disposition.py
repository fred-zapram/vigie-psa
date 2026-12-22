"""Blocs déplaçables d'un écran à deux colonnes : chacun range les siens, pour lui seul.

Un écran déclare ses blocs dans leur ordre d'origine ; `ranger` applique la disposition enregistrée
(comptes.Disposition). Un bloc apparu depuis (nouveau connecteur) garde sa colonne d'origine, à la fin.
"""
from comptes.models import Disposition

NB_COLONNES = 2
CLES_MAX = 60  # par écran : bien plus que de blocs, borne ce qu'un navigateur peut faire enregistrer


def bloc(cle, colonne, gabarit="", html=""):
    return {"cle": cle, "colonne": colonne, "gabarit": gabarit, "html": html}


def _enregistree(user, ecran):
    d = Disposition.objects.filter(utilisateur=user, ecran=ecran).first()
    return d.colonnes if d else None


def ranger(user, ecran, blocs):
    """Contexte de `_colonnes.html` : les blocs par colonne, et si la disposition est personnelle."""
    choix = _enregistree(user, ecran)
    place = {cle: (c, i) for c, cles in enumerate(choix or []) for i, cle in enumerate(cles)}
    colonnes = [[] for _x in range(NB_COLONNES)]
    for b in sorted(blocs, key=lambda b: place.get(b["cle"], (0, CLES_MAX))[1]):
        colonnes[place[b["cle"]][0] if b["cle"] in place else b["colonne"]].append(b)
    return {"colonnes": colonnes, "ecran_blocs": ecran, "disposition_perso": choix is not None}


def valider(recu):
    """Les colonnes envoyées par le navigateur, ou None si elles n'ont pas la forme attendue."""
    if not isinstance(recu, list) or len(recu) != NB_COLONNES or not all(isinstance(c, list) for c in recu):
        return None
    cles = [x for c in recu for x in c]
    if len(cles) > CLES_MAX or len(set(map(str, cles))) != len(cles):
        return None
    if not all(isinstance(x, str) and 0 < len(x) <= 60 for x in cles):
        return None
    return recu


def enregistrer(user, ecran, colonnes):
    """Garde la place des blocs absents de la page (un connecteur que ce client n'a pas) : chacun reste
    derrière le bloc qu'il suivait."""
    presents = {x for c in colonnes for x in c}
    resultat = [list(c) for c in colonnes]
    for i, ancienne in enumerate(_enregistree(user, ecran) or []):
        precedent = None
        for cle in ancienne:
            if cle not in presents:
                cible = next((c for c in resultat if precedent in c), None)
                if cible is None:
                    resultat[i].insert(0, cle)
                else:
                    cible.insert(cible.index(precedent) + 1, cle)
            precedent = cle
    Disposition.objects.update_or_create(utilisateur=user, ecran=ecran, defaults={"colonnes": resultat})


def retablir(user, ecran):
    Disposition.objects.filter(utilisateur=user, ecran=ecran).delete()
