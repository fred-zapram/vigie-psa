"""Suggestions pendant la frappe des champs de recherche (espace/recherche.py) et des lignes de devis."""
from functools import reduce
from operator import or_

from django.db.models import Case, IntegerField, Q, Value, When
from django.http import Http404, JsonResponse
from django.utils.translation import gettext as _

from catalogue.models import Article
from clients.models import Client, Contact
from commercial.models import Opportunite, Prestation
from langues.nombres import montant

from .views import ecran

MAXIMUM = 20

# Modules qui donnent accès à chaque genre de suggestion (un seul suffit).
MODULES = {
    "clients": {"relation_client", "commercial"},
    "contacts": {"relation_client", "commercial"},
    "affaires": {"commercial"},
    "articles": {"commercial", "produits", "commandes", "achats"},
    "catalogue": {"commercial"},
}


def filtrer(qs, texte, *champs):
    """Chaque mot tapé doit se trouver dans l'un des champs ; ce qui commence par le texte passe devant."""
    texte = " ".join((texte or "").split())
    if not texte:
        return qs
    for mot in texte.split():
        qs = qs.filter(reduce(or_, (Q(**{f"{c}__icontains": mot}) for c in champs)))
    debut = Q(**{f"{champs[0]}__istartswith": texte})
    return qs.annotate(rang_=Case(When(debut, then=Value(0)), default=Value(1), output_field=IntegerField())
                       ).order_by("rang_", champs[0], "pk")


def _entier(valeur):
    return int(valeur) if str(valeur or "").isdigit() else None


# --- Ce que montre chaque suggestion : {id, texte, detail, …} ------------------------------------

def element_client(c):
    return {"id": c.pk, "texte": c.nom, "detail": " · ".join(x for x in (c.code_client, c.get_statut_display()) if x)}


def element_contact(c):
    return {"id": c.pk, "texte": str(c), "detail": " · ".join(x for x in (c.role, c.email) if x)}


def element_affaire(o):
    return {"id": o.pk, "texte": o.intitule, "detail": o.client.nom}


def element_article(a):
    prix = f"{montant(a.prix_vente_ht, 2)} / {a.get_unite_display()}" if a.prix_vente_ht is not None else ""
    return {"id": a.pk, "texte": a.libelle,
            "detail": " · ".join(x for x in (a.reference, a.marque, a.reference_fabricant, prix) if x),
            "libelle": a.libelle, "unite": a.get_unite_display(), "decimales": a.quantite_decimale,
            "prix_mensuel": str(a.prix_mensuel_ht) if a.prix_mensuel_ht is not None else ""}


def element_prestation(p):
    return {"id": p.pk, "texte": p.libelle, "detail": f"{montant(p.prix_unitaire, 2)} / {p.get_unite_display()}",
            "decimales": True}


def _clients(request, q):
    qs = Client.objects.exclude(statut=Client.Statut.ARCHIVE).order_by("nom")
    return [element_client(c) for c in filtrer(qs, q, "nom", "code", "code_client", "email")[:MAXIMUM]]


def _contacts(request, q):
    client = _entier(request.GET.get("client"))
    if client is None:
        return []
    qs = Contact.objects.filter(clients=client).order_by("nom", "prenom")
    return [element_contact(c) for c in filtrer(qs, q, "nom", "prenom", "email", "role")[:MAXIMUM]]


def _affaires(request, q):
    qs = Opportunite.objects.select_related("client").order_by("-modifie_le")
    client = _entier(request.GET.get("client"))
    if client is not None:
        qs = qs.filter(client=client)
    return [element_affaire(o) for o in filtrer(qs, q, "intitule", "client__nom")[:MAXIMUM]]


def _articles(request, q):
    qs = Article.objects.filter(actif=True)
    # Dans un contrat, les articles récurrents sont proposés d'abord.
    qs = qs.order_by("-recurrent", "libelle") if request.GET.get("recurrent") else qs.order_by("libelle")
    trouves = filtrer(qs, q, "libelle", "reference", "marque", "reference_fabricant", "ean")
    if q and request.GET.get("recurrent"):
        trouves = trouves.order_by("-recurrent", "rang_", "libelle")
    return [element_article(a) for a in trouves[:MAXIMUM]]


def _catalogue(request, q):
    """Lignes de devis : prestations puis articles, préfixés « p » ou « a »."""
    prestations = filtrer(Prestation.objects.filter(actif=True).order_by("libelle"), q, "libelle")[:MAXIMUM // 2]
    trouves = [{**element_prestation(p), "id": f"p{p.pk}", "groupe": _("Prestations")} for p in prestations]
    articles = _articles(request, q)[:MAXIMUM - len(trouves)]
    return trouves + [{**a, "id": f"a{a['id']}", "groupe": _("Produits et services")} for a in articles]


GENRES = {"clients": _clients, "contacts": _contacts, "affaires": _affaires, "articles": _articles,
          "catalogue": _catalogue}


@ecran
def suggestions(request, genre):
    if genre not in GENRES or not MODULES[genre] & set(request.modules):
        raise Http404
    return JsonResponse({"resultats": GENRES[genre](request, request.GET.get("q", "").strip()[:100])})
