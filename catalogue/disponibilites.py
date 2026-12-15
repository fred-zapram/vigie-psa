"""Aide à la décision du commercial : stock interne et stock des fournisseurs d'un article.

Réservé aux écrans de l'équipe (fiche article, saisie et fiche du devis) ; jamais sur le PDF ni le portail.
Chaque source fournisseur est une fonction (article) -> dict | None, enregistrée dans SOURCES. Le lot
« synchro fournisseurs » y ajoutera les tarifs importés (ACTN, SQP…) et le store UniFi.
Les réponses des API sont gardées 15 minutes en cache.
"""
import logging
from decimal import Decimal

from django.core.cache import cache

journal = logging.getLogger(__name__)
DUREE_CACHE = 15 * 60


def stock_interne(article):
    from installation.options import option_active
    if not option_active("achats_stock") or article.type != article.Type.PRODUIT:
        return None
    from achats.models import quantite_en_stock
    return {"stock": quantite_en_stock(article)}


def _reference_chez(article, mot):
    """Référence de l'article chez le fournisseur dont le nom contient `mot` (prix fournisseurs)."""
    try:
        t = article.tarifs_fournisseurs.filter(fournisseur__nom__icontains=mot).exclude(reference="").first()
    except Exception:  # module achats absent
        return ""
    return t.reference if t else ""


def ingram(article):
    from integrations.registre import actif
    c = actif("ingram")
    if c is None or not (article.reference_fabricant or _reference_chez(article, "ingram")):
        return None
    cle = f"dispo:ingram:{article.pk}:{article.reference_fabricant}"
    trouve = cache.get(cle)
    if trouve is not None:
        return trouve or None
    resultat = {}
    try:
        reference = _reference_chez(article, "ingram")
        if not reference:
            produits, _total = c.api.rechercher(article.reference_fabricant, par_page=10)
            cible = article.reference_fabricant.replace(" ", "").upper()
            reference = next((p["reference"] for p in produits
                              if p["ref_fabricant"].replace(" ", "").upper() == cible), "")
        if reference:
            p = c.api.prix_et_dispo([reference]).get(reference) or {}
            resultat = {"fournisseur": "Ingram Micro", "reference": reference, "stock": p.get("stock"),
                        "prix_achat": p.get("prix_achat"), "prix_public": p.get("prix_public"),
                        "devise": p.get("devise") or "EUR", "erreur": p.get("erreur", "")}
    except Exception as e:  # une API en panne ne bloque jamais le devis
        journal.warning("Disponibilité Ingram de %s : %s", article, e)
        return {"fournisseur": "Ingram Micro", "erreur": str(e)[:200]}
    cache.set(cle, resultat, DUREE_CACHE)
    return resultat or None


SOURCES = [ingram]


def disponibilites(article):
    fournisseurs = []
    for source in SOURCES:
        d = source(article)
        if d:
            fournisseurs.append(d)
    return {"interne": stock_interne(article), "fournisseurs": fournisseurs}


def en_json(d):
    def conv(v):
        if isinstance(v, Decimal):
            return float(v)
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v
    return conv(d)
