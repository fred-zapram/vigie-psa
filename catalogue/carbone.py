"""Bilan carbone du matériel fourni : quantité réalisée des lignes « produit » des bons de commande
(confirmés, en cours ou terminés) × empreinte unitaire de l'article (fabricant, sinon facteur ADEME)."""
from collections import defaultdict
from decimal import Decimal

ZERO = Decimal("0")


def lignes_materiel(clients=None, annee=None):
    from commandes.models import BonCommande, LigneBonCommande
    qs = (LigneBonCommande.objects.filter(type=LigneBonCommande.Type.PRODUIT, article__isnull=False)
          .exclude(bon_commande__statut__in=[BonCommande.Statut.BROUILLON, BonCommande.Statut.ANNULE])
          .select_related("article__categorie_carbone", "bon_commande__client"))
    if clients is not None:
        qs = qs.filter(bon_commande__client__in=clients)
    if annee:
        qs = qs.filter(bon_commande__cree_le__year=annee)
    return qs


def bilan(clients=None, annee=None):
    """{total, par_client, par_article, sans_donnee, quantite} en kg CO2e."""
    total, quantite = ZERO, ZERO
    par_client = defaultdict(lambda: ZERO)
    par_article = {}
    sans_donnee = {}
    for l in lignes_materiel(clients, annee):
        q = l.quantite_facturable or ZERO
        if not q:
            continue
        a = l.article
        e = a.empreinte_kgco2e
        if e is None:
            sans_donnee[a.pk] = a
            continue
        kg = q * e
        total += kg
        quantite += q
        par_client[l.bon_commande.client] += kg
        ligne = par_article.setdefault(a.pk, {"article": a, "quantite": ZERO, "kg": ZERO})
        ligne["quantite"] += q
        ligne["kg"] += kg
    return {
        "total": total, "quantite": quantite,
        "par_client": sorted(par_client.items(), key=lambda x: -x[1]),
        "par_article": sorted(par_article.values(), key=lambda x: -x["kg"]),
        "sans_donnee": sorted(sans_donnee.values(), key=lambda a: a.libelle),
    }
