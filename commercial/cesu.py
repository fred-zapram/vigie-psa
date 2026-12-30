"""Devis CESU : estimation des cotisations que le client paiera en plus du salaire net.

Même méthode que le CESU : le brut se déduit du net par le taux salarial, les cotisations patronales se calculent sur
le brut, puis viennent la santé au travail (plafonnée par mois) et la déduction forfaitaire par heure. Indicatif :
hors Alsace-Moselle, hors exonérations liées à l'âge ou au handicap. Les taux se règlent (DEVIS_CESU_…).
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

SANTE_TAUX, SANTE_PLAFOND = Decimal("2.7"), Decimal("5")


def cotisations(net, heures=0):
    """Cotisations salariales et patronales, à l'euro près, pour un salaire net. `heures` : pour la déduction."""
    net = Decimal(net)
    if net <= 0:
        return Decimal(0)
    brut = net * 100 / (100 - settings.DEVIS_CESU_TAUX_SALARIAL)
    patronales = brut * settings.DEVIS_CESU_TAUX_PATRONAL / 100
    sante = min(brut * SANTE_TAUX / 100, SANTE_PLAFOND)
    # La déduction ne peut pas dépasser ce que doit l'employeur.
    deduction = min(settings.DEVIS_CESU_DEDUCTION_HEURE * Decimal(heures), patronales)
    return (brut - net + patronales + sante - deduction).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def estimation(prop):
    """Salaire net, déplacements, cotisations et coût total du devis, ponctuel et mensuel. None si une ligne ne se
    compte pas en heures. Les déplacements sont remboursés : pas de cotisations (dans la limite du barème fiscal)."""
    if not prop.a_l_heure:
        return None
    lignes = list(prop.lignes.all())
    resultat = {"annee": settings.DEVIS_CESU_TAUX_ANNEE, "deduction": settings.DEVIS_CESU_DEDUCTION_HEURE,
                "deplacements": any(l.deplacement for l in lignes)}
    for cle, recurrent in (("ponctuel", False), ("mensuel", True)):
        lot = [l for l in lignes if l.recurrent == recurrent]
        net = sum((l.total for l in lot if not l.deplacement), Decimal(0))
        trajets = sum((l.total for l in lot if l.deplacement), Decimal(0))
        c = cotisations(net, sum(l.quantite for l in lot if not l.deplacement))
        resultat.update({cle: c, f"{cle}_net": net, f"{cle}_deplacement": trajets,
                         f"{cle}_total": net + trajets + c})
    return resultat
