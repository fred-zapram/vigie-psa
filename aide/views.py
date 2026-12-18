"""Centre d'aide : la documentation du dépôt (docs/), lisible dans le PSA par toute l'équipe."""
from django.http import Http404
from django.shortcuts import redirect, render

from espace.views import ecran

from . import rendu


@ecran
def accueil(request):
    question = (request.GET.get("q") or "").strip()[:100]
    return render(request, "aide/accueil.html", {
        "rubriques": rendu.rubriques(), "q_aide": question,
        "resultats": rendu.chercher(question) if question else None})


@ecran
def article(request, chemin):
    if chemin.endswith(".md"):
        return redirect("aide_guide", chemin[:-3])
    a = rendu.article(chemin.rstrip("/"))
    if a is None:
        raise Http404("Article inconnu")
    rubrique, precedent, suivant = rendu.voisins(a.chemin)
    return render(request, "aide/article.html", {
        "article": a, "rubrique": rubrique, "precedent": precedent, "suivant": suivant})


@ecran
def journal(request):
    """Journal des versions (CHANGELOG.md) : ce qui a changé, version par version."""
    a = rendu.journal()
    if a is None:
        raise Http404("Journal des versions absent")
    return render(request, "aide/journal.html", {"article": a})
