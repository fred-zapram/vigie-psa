"""Écrans du plan : celui d'un client, et les modèles (« Documentation › Modèles »).

Les deux partagent le même éditeur (documentation/_plan.html). Chaque geste est un envoi de
formulaire ; documentation.js le fait sans recharger la page et en reprend l'éditeur, l'avancement et le modèle.
"""
from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from clients.models import Client
from espace.views import ecran

from . import rendu, structure
from .forms import ModeleForm, SectionModeleForm
from .models import Documentation, ModeleDocumentation


def _entier(valeur):
    try:
        return int(valeur)
    except (TypeError, ValueError):
        return None


@transaction.atomic
def _geste(request, proprietaire, classe=structure.Plan):
    """Applique le geste demandé et renvoie l'identifiant HTML de la ligne à remettre au point."""
    type(proprietaire).objects.select_for_update().get(pk=proprietaire.pk)  # un geste à la fois
    # Boutons : « action:niveau:section[:rang] » ; le nom et le titre d'origine viennent à part.
    action, niveau, pk, rang = (request.POST.get("geste", "").split(":") + ["", "", ""])[:4]
    pk, rang = _entier(pk), _entier(rang)
    ancien = request.POST.get(f"ancien-{pk}-{rang}") if niveau == "titre" else None
    plan = classe(proprietaire)
    point = f"l-{niveau}-{pk}" + (f"-{rang}" if niveau == "titre" else "")
    if action == "ajouter":
        section, niveau = plan.ajouter(niveau, pk)
        plan.enregistrer(request.user)
        if niveau == "titre":
            return f"l-titre-{section.pk}-{len(structure.titres(section.contenu))}", True
        return f"l-{niveau}-{section.pk}", True
    if action == "renommer":
        plan.renommer(niveau, pk, request.POST.get("nom", ""), rang, ancien)
    elif action == "supprimer":
        avant = 0 if plan.est_modele else proprietaire.corbeille.count()
        plan.supprimer(niveau, pk, rang, ancien, request.user)
        plan.enregistrer(request.user)
        if not plan.est_modele and proprietaire.corbeille.count() > avant:
            messages.success(request, _("Supprimé du plan. Le texte est dans la corbeille, en bas de la page."))
        else:
            messages.success(request, _("Supprimé du plan."))
        return "", False
    elif action in ("monter", "descendre"):
        sens = -1 if action == "monter" else 1
        plan.deplacer(niveau, pk, sens, rang, ancien)
        if niveau == "titre":
            dernier = len(structure.titres(plan.lieu(pk)[2].contenu))
            point = f"l-titre-{pk}-{min(max(rang + sens, 1), dernier)}"
    elif action == "poser" and niveau in ("partie", "chapitre", "section"):
        plan.poser_avant(niveau, pk, rang)
    elif action == "bloc":
        section = plan.ajouter_bloc(request.POST.get("bloc", ""), request.POST.get("bloc_nom", ""),
                                    _entier(request.POST.get("bloc_partie")))
        plan.enregistrer(request.user)
        return f"l-chapitre-{section.pk}", False
    elif action == "restaurer" and not plan.est_modele:
        ancienne = get_object_or_404(proprietaire.corbeille, pk=pk)
        section = plan.inserer(ancienne, ancienne.contenu)
        plan.enregistrer(request.user)
        ancienne.delete()
        messages.success(request, _("« %(nom)s » est de retour dans le plan.") % {"nom": section.intitule})
        return f"l-section-{section.pk}", False
    elif action == "effacer" and not plan.est_modele:
        get_object_or_404(proprietaire.corbeille, pk=pk).delete()
        messages.success(request, _("Texte effacé définitivement."))
        return "", False
    else:
        raise structure.ErreurPlan(_("Geste inconnu."))
    plan.enregistrer(request.user)
    return point, False


def _arbre(plan):
    """Le plan prêt à afficher, avec les titres « ## » de chaque section."""
    def ligne(s):
        return {"section": s, "titres": list(enumerate(structure.titres(s.contenu), 1))}
    return [{"partie": p, "nb": sum(len(c.sections) for c in p.chapitres), "chapitres": [
        {"chapitre": c, "directe": ligne(c.directe) if c.directe else None, "nb": len(c.titrees),
         "sections": [ligne(s) for s in c.titrees]} for c in p.chapitres]} for p in plan.parties]


def editeur(request, proprietaire, gabarit, contexte, classe=structure.Plan):
    """Affiche l'éditeur de plan ou y applique un geste. `contexte` donne aussi `lien_section`, l'adresse
    d'une section sans son identifiant, et `lien_fin`, ce qui le suit."""
    point, nommer = "", False
    if request.method == "POST":
        try:
            point, nommer = _geste(request, proprietaire, classe)
        except structure.ErreurPlan as e:
            messages.error(request, str(e))
        if request.headers.get("X-Requested-With") != "fetch":
            return redirect(request.path + (f"#{point}" if point else ""))
        proprietaire = type(proprietaire).objects.get(pk=proprietaire.pk)
    plan = classe(proprietaire)
    contexte = contexte(proprietaire) | {
        "arbre": _arbre(plan), "est_modele": plan.est_modele, "point": point, "nommer": nommer,
        "blocs": [(code, _(libelle)) for code, (libelle, _c, _s) in classe.blocs_types.items()]}
    return render(request, gabarit, contexte)


def contenu_type(request, s, form, **contexte):
    """Écran d'un contenu type (documentation ou document de projet) : les sections du modèle à gauche, le
    texte et son aperçu à droite. `contexte` : modele, plan_url, lien_section, fil, aide, apercu(texte)."""
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("« %(intitule)s » enregistrée.") % {"intitule": s.intitule})
        return redirect(request.path)
    groupes = []
    for x in contexte["modele"].sections.all():
        if not groupes or groupes[-1]["cle"] != (x.partie, x.chapitre):
            partie = x.partie if not groupes or groupes[-1]["cle"][0] != x.partie else ""
            groupes.append({"cle": (x.partie, x.chapitre), "partie": partie, "nom": x.chapitre, "sections": []})
        groupes[-1]["sections"].append(x)
    texte = form["contenu"].value() or ""
    return render(request, "documentation/contenu_type.html", contexte | {
        "section": s, "form": form, "groupes": groupes, "texte": texte, "apercu": contexte["apercu"](texte)})


@ecran
def plan_client(request, pk):
    client = get_object_or_404(Client, pk=pk)
    doc = Documentation.objects.filter(client=client).first()
    if doc is None:
        return redirect("doc_edition", pk=pk)
    action = request.POST.get("action")
    if action == "modele":
        modele = get_object_or_404(ModeleDocumentation, pk=_entier(request.POST.get("modele")), actif=True)
        structure.changer_modele(doc, modele)
        messages.success(request, _("Le plan suit maintenant le modèle « %(nom)s ».") % {"nom": modele.nom})
        return redirect("doc_plan", pk=pk)
    if action == "completer":
        n = structure.completer(doc, {_entier(x) for x in request.POST.getlist("section")})
        if n:
            messages.success(request, _("Sections ajoutées au plan : %(n)s.") % {"n": n})
        return redirect("doc_plan", pk=pk)
    if action == "enregistrer_modele":
        return _creer_modele(request, doc) or redirect("doc_plan", pk=pk)
    return editeur(request, doc, "documentation/plan.html", lambda d: {
        "doc": d, "client": client, "lien_section": f"/documentation/{pk}/?section=", "avancement": d.avancement(), "corbeille": d.corbeille.all(),
        "manquantes": structure.manquantes(d), "sites": client.sites.all(),
        "modeles": ModeleDocumentation.objects.filter(actif=True)})


def _creer_modele(request, source=None):
    """Crée un modèle et renvoie vers son écran ; None (et un message) si le nom ne convient pas."""
    nom = " ".join(request.POST.get("nom", "").split())[:80]
    if not nom:
        messages.error(request, _("Donnez un nom au modèle."))
    elif ModeleDocumentation.objects.filter(nom__iexact=nom).exists():
        messages.error(request, _("Un modèle porte déjà ce nom."))
    else:
        modele = structure.nouveau_modele(nom, source)
        messages.success(request, _("Modèle « %(nom)s » créé.") % {"nom": nom})
        return redirect("doc_modele", pk=modele.pk)
    return None


@ecran
def modeles(request):
    if request.method == "POST":
        source = None
        if request.POST.get("source"):
            source = get_object_or_404(ModeleDocumentation, pk=_entier(request.POST["source"]))
        return _creer_modele(request, source) or redirect("doc_modeles")
    liste = ModeleDocumentation.objects.annotate(
        nb_sections=Count("sections", distinct=True), nb_clients=Count("documentations", distinct=True)).order_by("ordre", "nom")
    libelles = dict(Client.Categorie.choices)
    return render(request, "documentation/modeles.html", {
        "modeles": [(m, ", ".join(str(libelles[c]) for c in m.categories if c in libelles)) for m in liste]})


@ecran
def modele(request, pk):
    m = get_object_or_404(ModeleDocumentation, pk=pk)
    return editeur(request, m, "documentation/modele.html", lambda x: {
        "modele": x, "lien_section": f"/documentation/modeles/{pk}/section/", "lien_fin": "/"})


@ecran
def modele_reglages(request, pk):
    m = get_object_or_404(ModeleDocumentation, pk=pk)
    if request.method == "POST" and request.POST.get("supprimer"):
        m.delete()
        messages.success(request, _("Modèle supprimé. Les documentations des clients ne changent pas."))
        return redirect("doc_modeles")
    form = ModeleForm(request.POST or None, instance=m)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Modèle enregistré."))
        return redirect("doc_modele", pk=pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Réglages du modèle"), "retour": f"/documentation/modeles/{pk}/", "supprimable": True,
        "fil": [(_("Documentation"), "/documentation/"), (_("Modèles"), "/documentation/modeles/"),
                (m.nom, f"/documentation/modeles/{pk}/")]})


@ecran
def modele_section(request, pk, section):
    m = get_object_or_404(ModeleDocumentation, pk=pk)
    s = get_object_or_404(m.sections, pk=section)
    return contenu_type(
        request, s, SectionModeleForm(request.POST or None, instance=s), modele=m, apercu=rendu.html,
        plan_url=f"/documentation/modeles/{pk}/", lien_section=f"/documentation/modeles/{pk}/section/",
        fil=[(_("Modèles de documentation"), "/documentation/modeles/"), (m.nom, f"/documentation/modeles/{pk}/")],
        aide=_("Inséré par « Insérer le contenu type » pendant la rédaction. Les documentations déjà commencées gardent le leur."))
