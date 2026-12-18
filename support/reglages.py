"""Réglages > Catégories de tickets : ajouter, renommer, ranger, masquer du portail, désactiver.

Deux niveaux au plus (Messagerie › Outlook). Une catégorie déjà utilisée ne se supprime pas : on la
désactive, les tickets qui l'ont la gardent mais elle n'est plus proposée.
"""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from droits.views import administrateur

from .forms import CategorieForm
from .models import Categorie, Probleme, RegleAutomatique, ReponseType


def _arbre():
    """[(catégorie, [sous-catégories])], chaque catégorie annotée de son nombre de tickets et de tickets ouverts."""
    from .models import Ticket
    termines = list(Ticket.STATUTS_TERMINES)
    qs = Categorie.objects.annotate(
        n_tickets=Count("tickets", distinct=True),
        n_ouverts=Count("tickets", filter=~Q(tickets__statut__in=termines), distinct=True)).order_by("ordre", "nom")
    tout = list(qs)
    enfants = {}
    for c in tout:
        if c.parent_id:
            enfants.setdefault(c.parent_id, []).append(c)
    return [(c, enfants.get(c.pk, [])) for c in tout if not c.parent_id]


def _usages(c):
    """Ce qui empêche de supprimer la catégorie (et ses sous-catégories) : textes à afficher."""
    ids = [c.pk, *c.sous_categories.values_list("pk", flat=True)]
    from .models import Ticket
    usages = []
    for modele, libelle in ((Ticket, _("tickets")), (Probleme, _("problèmes")),
                            (RegleAutomatique, _("règles automatiques")), (ReponseType, _("réponses types"))):
        n = modele.objects.filter(categorie__in=ids).count()
        if n:
            usages.append(f"{n} {libelle}")
    return usages


@administrateur
def categories(request, pk=None):
    """Liste des catégories, avec le formulaire d'ajout, ou de modification si `pk`."""
    instance = get_object_or_404(Categorie, pk=pk) if pk else None
    if request.method == "POST":
        form = CategorieForm(request.POST, instance=instance)
        if form.is_valid():
            c = form.save()
            messages.success(request, (_("Catégorie « %(nom)s » enregistrée.") if instance
                                       else _("Catégorie « %(nom)s » ajoutée.")) % {"nom": c})
            return redirect("reglages_categories")
    else:
        initial = {}
        if not instance and request.GET.get("parent", "").isdigit():
            initial["parent"] = request.GET["parent"]
        form = CategorieForm(instance=instance, initial=initial)
    arbre = _arbre()
    return render(request, "support/reglages_categories.html", {
        "arbre": arbre, "form": form, "instance": instance,
        "total": sum(1 + len(e) for _c, e in arbre),
        "actives": Categorie.objects.filter(actif=True).count()})


@administrateur
@require_POST
def basculer(request, pk):
    """Désactive ou réactive. Désactiver un premier niveau désactive aussi ce qu'il contient (dans les formulaires)."""
    c = get_object_or_404(Categorie, pk=pk)
    c.actif = not c.actif
    c.save(update_fields=["actif"])
    if c.actif:
        messages.success(request, _("« %(nom)s » est de nouveau proposée.") % {"nom": c})
    else:
        messages.success(request, _("« %(nom)s » n'est plus proposée. Les tickets qui l'ont la gardent.") % {"nom": c})
    return redirect("reglages_categories")


@administrateur
@require_POST
def supprimer(request, pk):
    c = get_object_or_404(Categorie, pk=pk)
    usages = _usages(c)
    if usages:
        messages.error(request, _("« %(nom)s » est utilisée (%(usages)s) : désactivez-la plutôt.") % {
            "nom": c, "usages": ", ".join(usages)})
        return redirect("reglages_categories")
    nom = str(c)
    c.delete()
    messages.success(request, _("Catégorie « %(nom)s » supprimée.") % {"nom": nom})
    return redirect("reglages_categories")
