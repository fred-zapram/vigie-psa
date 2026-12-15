from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from espace.views import ecran

from .forms import ArticleForm, DoublonsForm, PaliersFormSet
from .models import Article, chercher_doublons, marques_connues
from django.utils.translation import gettext as _


@ecran
def catalogue(request):
    q = request.GET.get("q", "").strip()
    type_ = request.GET.get("type", "")
    base = Article.objects.filter(actif=True) if request.GET.get("inactifs") != "1" else Article.objects.all()
    if q:
        base = base.filter(Q(libelle__icontains=q) | Q(reference__icontains=q) | Q(marque__icontains=q)
                           | Q(reference_fabricant__icontains=q) | Q(ean__icontains=q)
                           | Q(fournisseur__icontains=q))
    compteurs = dict(base.values_list("type").annotate(n=Count("id")))
    onglets = [("", _("Tous"), sum(compteurs.values()))] + [
        (k, f"{v}s", compteurs.get(k, 0)) for k, v in Article.Type.choices]
    liste = base.filter(type=type_) if type_ in Article.Type.values else base
    page = Paginator(liste, 50).get_page(request.GET.get("page"))
    return render(request, "catalogue/liste.html", {
        "page": page, "q": q, "type": type_, "onglets": onglets, "total": Article.objects.count()})


# --- Fiche article -----------------------------------------------------------------------------

def _achats_actif():
    from installation.options import option_active
    return option_active("achats_stock")


@ecran
def produit(request, pk):
    article = get_object_or_404(Article, pk=pk)
    contexte = {"a": article, "paliers": article.paliers.all(), "historique": article.historique_prix.select_related("par")[:30],
                "achats": _achats_actif()}
    if contexte["achats"]:
        from achats.models import NumeroSerie, quantite_en_stock, suivi_serie
        contexte.update(
            tarifs=article.tarifs_fournisseurs.select_related("fournisseur"),
            en_stock=quantite_en_stock(article), suivi_serie=suivi_serie(article),
            series_en_stock=NumeroSerie.objects.filter(article=article,
                                                       statut=NumeroSerie.Statut.EN_STOCK).count())
    return render(request, "catalogue/fiche.html", contexte)


@ecran
def produit_modifier(request, pk=None):
    article = get_object_or_404(Article, pk=pk) if pk else None
    achats = _achats_actif()
    donnees = request.POST or None
    form = ArticleForm(donnees, instance=article, achats=achats,
                       initial={} if article else {"type": request.GET.get("type") or Article.Type.PRODUIT})
    paliers = PaliersFormSet(donnees, instance=article or Article(), prefix="paliers")
    tarifs = None
    if achats:
        from achats.forms import TarifsArticleFormSet
        tarifs = TarifsArticleFormSet(donnees, instance=article or Article(), prefix="tarifs")
    if request.method == "POST" and form.is_valid() and paliers.is_valid() and (tarifs is None or tarifs.is_valid()):
        with transaction.atomic():
            article = form.save(commit=False)
            article._par = request.user
            article.save()
            paliers.instance = article
            paliers.save()
            if tarifs is not None:
                from achats.models import ArticleFournisseur, ReglageStock
                tarifs.instance = article
                tarifs.save()
                habituel = article.tarifs_fournisseurs.filter(principal=True).select_related("fournisseur").first()
                if habituel and article.fournisseur != habituel.fournisseur.nom[:100]:
                    Article.objects.filter(pk=article.pk).update(fournisseur=habituel.fournisseur.nom[:100])
                reglage = getattr(article, "reglage_stock", None)
                if form.cleaned_data.get("suivi_serie") or reglage:
                    reglage = reglage or ReglageStock(article=article)
                    reglage.suivi_serie = form.cleaned_data.get("suivi_serie", False)
                    reglage.save()
        messages.success(request, _("Article %(ref)s enregistré.") % {"ref": article.reference})
        return redirect("produit", pk=article.pk)
    return render(request, "catalogue/formulaire.html", {
        "a": article, "form": form, "tarifs": tarifs, "paliers": paliers, "marques": marques_connues()})


@ecran
def doublons(request):
    """Articles déjà connus pour une référence fabricant ou un EAN (contrôle pendant la saisie)."""
    f = DoublonsForm(request.GET)
    if not f.is_valid():
        return JsonResponse({"articles": []})
    d = f.cleaned_data
    trouves = chercher_doublons(d["reference_fabricant"], d["marque"], d["ean"], exclure=d["exclure"])
    return JsonResponse({"articles": [
        {"url": reverse("produit", args=[a.pk]), "reference": a.reference, "libelle": a.libelle,
         "marque": a.marque, "reference_fabricant": a.reference_fabricant, "actif": a.actif}
        for a in trouves[:5]]})


@ecran
def prix(request, pk):
    """Prix d'une ligne de devis pour une quantité (tarif dégressif compris), avec le calcul (interne)."""
    article = get_object_or_404(Article, pk=pk)
    try:
        r = article.calculer_prix(request.GET.get("quantite", "1").replace(",", ".") or "1")
    except (ValidationError, ArithmeticError, ValueError) as e:
        messages_erreur = getattr(e, "messages", None) or [str(e)]
        return JsonResponse({"erreur": " ".join(messages_erreur)}, status=400)
    return JsonResponse({"libelle": article.libelle + r["suffixe"], "quantite": str(r["quantite"]),
                         "prix_unitaire": str(r["prix_unitaire"]), "total": str(r["total"]),
                         "detail": r["detail"], "recurrent": article.recurrent,
                         "degressif": article.mode_tarif != Article.ModeTarif.UNITAIRE})


@ecran
def disponibilite(request, pk):
    """Stock interne et chez les fournisseurs (aide à la décision, réservé à l'équipe)."""
    from .disponibilites import disponibilites, en_json
    article = get_object_or_404(Article, pk=pk)
    return JsonResponse(en_json(disponibilites(article)))


@ecran
def carbone(request):
    """Bilan carbone du matériel fourni (statistiques internes)."""
    from django.utils import timezone

    from .carbone import bilan
    from .models import CategorieCarbone
    annee = request.GET.get("annee", "")
    annee = int(annee) if annee.isdigit() else None
    return render(request, "catalogue/carbone.html", {
        "b": bilan(annee=annee), "annee": annee, "annees": range(timezone.localdate().year, 2025, -1),
        "categories": CategorieCarbone.objects.annotate(n=Count("articles"))})
