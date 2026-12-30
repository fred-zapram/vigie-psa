"""Écrans commerciaux : pipeline, affaires, pistes, propositions, relances."""
import json
from datetime import date
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalogue.models import Article
from clients.models import Client
from comptes.models import Profil
from droits.modules import utilisateurs_du_module
from espace.forms import (ActiviteForm, ActiviteRapideForm, OpportuniteForm, PisteForm,
                          PropositionForm, LignesFormSet)
from espace.views import ecran, suivant

from . import vues
from .models import Activite, Etape, Opportunite, Piste, Prestation, Proposition
from .services import marquer_acceptee, marquer_envoyee, marquer_refusee
from .suites import suites_de_vente
from django.utils.translation import gettext as _


# --- Pipeline ----------------------------------------------------------------

def _vue_pipeline(request):
    """Vue demandée (?vue=), retenue pour la personne, sinon son dernier choix."""
    demande = request.GET.get("vue")
    retenue = (Profil.objects.filter(utilisateur=request.user).values_list("vue_pipeline", flat=True).first()
               or Profil.VuePipeline.COLONNES)
    if demande not in Profil.VuePipeline.values or demande == retenue:
        return retenue
    Profil.objects.update_or_create(utilisateur=request.user, defaults={"vue_pipeline": demande})
    return demande


@ecran
def pipeline(request):
    vue = _vue_pipeline(request)
    tri = request.GET.get("tri", "")
    donnees = vues.Pipeline(request.user, q=request.GET.get("q", "").strip(),
                            commercial=request.GET.get("commercial", ""),
                            tri=tri if tri in vues.TRIS else "")
    filtres = urlencode({k: v for k, v in (("q", donnees.q), ("commercial", donnees.commercial)) if v})
    return render(request, f"commercial/pipeline/{vue}.html", {
        **donnees.resume(), **getattr(donnees, vue)(),
        "vue": vue, "vues": [(k, v, vues.ICONES[k]) for k, v in Profil.VuePipeline.choices],
        "q": donnees.q, "commercial": donnees.commercial, "tri": donnees.tri,
        "commerciaux": utilisateurs_du_module("commercial").order_by("first_name", "username"),
        "filtres": filtres, "aujourdhui": donnees.aujourdhui})


@ecran
@require_POST
def affaire_cloture(request, pk):
    """Date de clôture prévue changée sans quitter le pipeline : une date (vue Tableau, vide = sans date)
    ou un mois AAAA-MM (carte glissée dans la vue Prévision, le jour est gardé s'il existe)."""
    o = get_object_or_404(Opportunite, pk=pk)
    try:
        if "etape" in request.POST:
            jour = vues.date_dans_le_mois(request.POST["etape"], o.cloture_prevue)
        else:
            jour = date.fromisoformat(request.POST["date"]) if request.POST.get("date") else None
    except ValueError:
        return JsonResponse({"erreur": _("Date incomprise.")}, status=400)
    o.cloture_prevue = jour
    o.save(update_fields=["cloture_prevue", "modifie_le"])
    return JsonResponse({"ok": True})


@ecran
@require_POST
def deplacer(request, pk):
    """Glisser-déposer dans le pipeline (ou boutons d'étape sur la fiche)."""
    o = get_object_or_404(Opportunite, pk=pk)
    etape = get_object_or_404(Etape, pk=request.POST.get("etape"))
    ajax = request.headers.get("x-requested-with") == "fetch"
    if etape.nature == Etape.Nature.PERDUE and o.etape_id != etape.pk:
        url = f"/affaires/{o.pk}/perdue/"
        return JsonResponse({"aller": url}) if ajax else redirect(url)
    ordre = request.POST.get("ordre")
    if ordre:
        try:
            ids = [int(i) for i in json.loads(ordre)]
        except (ValueError, TypeError):
            ids = []
        for position, ident in enumerate(ids):
            Opportunite.objects.filter(pk=ident).update(position=position)
    deja_client = o.client.statut == Client.Statut.CLIENT
    if o.etape_id != etape.pk:
        o.changer_etape(etape)
        if etape.nature == Etape.Nature.GAGNEE:
            texte = _("Affaire gagnée.")
            if not deja_client:
                texte += _(" %(nom)s passe en client.") % {"nom": o.client.nom}
            messages.success(request, texte + " " + _("La suite à préparer est sur la fiche."))
            url = f"/affaires/{o.pk}/"
            return JsonResponse({"aller": url}) if ajax else redirect(url)
    if ajax:
        return JsonResponse({"ok": True})
    return redirect(suivant(request, f"/affaires/{o.pk}/"))


# --- Affaires ----------------------------------------------------------------

def _tous_refuses(o):
    """Tous les devis de l'affaire sont refusés : la classer perdue ou refaire une version."""
    statuts = set(o.propositions.values_list("statut", flat=True))
    return statuts == {Proposition.Statut.REFUSEE}


@ecran
def affaire_fiche(request, pk):
    o = get_object_or_404(Opportunite.objects.select_related("client", "etape", "contact", "piste",
                                                             "responsable"), pk=pk)
    return render(request, "commercial/affaire.html", {
        "o": o,
        "etapes": Etape.objects.all(),
        "propositions": o.propositions.prefetch_related("lignes"),
        "ref": o.proposition_de_reference,
        "actions": o.activites.filter(fait=False),
        "faites": o.activites.filter(fait=True).order_by("-fait_le")[:20],
        "action_form": ActiviteRapideForm(),
        "suites": suites_de_vente(o, request.modules) if o.etape.nature == Etape.Nature.GAGNEE else None,
        "tous_refuses": o.etape.nature == Etape.Nature.EN_COURS and _tous_refuses(o),
        "commerciaux": utilisateurs_du_module("commercial"),
    })


@ecran
@require_POST
def affaire_commercial(request, pk):
    """Choix rapide du commercial sur la fiche d'affaire (prospect, client sans commercial)."""
    o = get_object_or_404(Opportunite, pk=pk)
    choix = request.POST.get("responsable", "")
    commercial = utilisateurs_du_module("commercial").filter(pk=choix).first() if choix.isdigit() else None
    if choix and not commercial:
        messages.error(request, _("Ce compte n'a pas accès au module Commerce."))
        return redirect("affaire", pk=pk)
    o.responsable = commercial
    o.save(update_fields=["responsable", "modifie_le"])
    # Les relances encore sans responsable suivent l'affaire.
    o.activites.filter(fait=False, responsable__isnull=True).update(responsable=commercial)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": True})
    messages.success(request, _("Commercial : %(valeur)s.") % {"valeur": commercial.get_full_name() or commercial.username} if commercial
                     else _("Affaire sans commercial."))
    return redirect("affaire", pk=pk)


@ecran
def affaire_formulaire(request, pk=None):
    o = get_object_or_404(Opportunite, pk=pk) if pk else None
    initial = {"responsable": request.user}
    if request.GET.get("client"):
        initial["client"] = request.GET["client"]
    form = OpportuniteForm(request.POST or None, instance=o, initial=None if o else initial)
    if request.method == "POST":
        if "supprimer" in request.POST and o:
            client = o.client_id
            o.delete()
            messages.success(request, _("Affaire supprimée."))
            return redirect("client", pk=client)
        if form.is_valid():
            etape = form.cleaned_data["etape"]
            nouvelle = form.save(commit=False)
            if o:
                nouvelle.etape = Opportunite.objects.get(pk=o.pk).etape
                nouvelle.save()
                if nouvelle.etape_id != etape.pk:
                    nouvelle.changer_etape(etape)
            else:
                nouvelle.save()
                if etape.est_close:
                    nouvelle.changer_etape(etape)
            messages.success(request, _("Affaire enregistrée."))
            return redirect("affaire", pk=nouvelle.pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Modifier « %(o)s »") % {"o": o} if o else _("Nouvelle affaire"),
        "retour": f"/affaires/{o.pk}/" if o else "/pipeline/", "supprimable": bool(o),
        "fil": [(_("Pipeline"), "/pipeline/")] + ([(o.intitule, f"/affaires/{o.pk}/")] if o else [])})


@ecran
def affaire_perdue(request, pk):
    o = get_object_or_404(Opportunite, pk=pk)
    if request.method == "POST":
        motif = request.POST.get("motif_perte", "").strip()
        if motif:
            o.motif_perte = motif[:200]
            o.save(update_fields=["motif_perte"])
            o.changer_etape(Etape.objects.filter(nature=Etape.Nature.PERDUE).first())
            messages.success(request, _("Affaire classée perdue."))
            return redirect("pipeline")
        messages.error(request, _("Indiquer pourquoi l'affaire est perdue."))
    return render(request, "commercial/perdue.html", {"o": o, "motif": o.motif_perte})


@ecran
@require_POST
def action_ajouter(request):
    """Ajoute une relance à un client, une affaire ou une piste."""
    form = ActiviteRapideForm(request.POST)
    if form.is_valid():
        a = form.save(commit=False)
        a.responsable = request.user
        for champ, modele in (("opportunite", Opportunite), ("piste", Piste), ("client", Client)):
            ident = request.POST.get(champ)
            if ident:
                setattr(a, champ, get_object_or_404(modele, pk=ident))
        a.save()
        messages.success(request, _("Relance ajoutée."))
    else:
        messages.error(request, _("La relance n'a pas été ajoutée : objet manquant."))
    return redirect(suivant(request, "/relances/"))


@ecran
@require_POST
def action_basculer(request, pk):
    a = get_object_or_404(Activite, pk=pk)
    a.fait = not a.fait
    if a.fait and request.POST.get("resultat"):
        a.resultat = request.POST["resultat"]
    a.save()
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"fait": a.fait})
    messages.success(request, _("C'est fait.") if a.fait else _("Remise à faire."))
    return redirect(suivant(request, "/relances/"))


# --- Relances ----------------------------------------------------------------

@ecran
def relances(request):
    aujourdhui = timezone.localdate()
    a_faire = Activite.objects.filter(fait=False).select_related("client", "opportunite", "piste")
    groupes = [
        (_("En retard"), "retard", a_faire.filter(echeance__lt=aujourdhui)),
        (_("Aujourd'hui"), "jour", a_faire.filter(echeance=aujourdhui)),
        (_("À venir"), "venir", a_faire.filter(echeance__gt=aujourdhui)),
    ]
    faites = (Activite.objects.filter(fait=True).select_related("client", "opportunite", "piste")
              .order_by("-fait_le")[:15])
    return render(request, "commercial/relances.html", {
        "groupes": groupes, "faites": faites, "aujourdhui": aujourdhui})


@ecran
def action_formulaire(request, pk=None):
    a = get_object_or_404(Activite, pk=pk) if pk else None
    initial = {}
    for champ in ("client", "opportunite"):
        if request.GET.get(champ):
            initial[champ] = request.GET[champ]
    form = ActiviteForm(request.POST or None, instance=a, initial=initial)
    retour = suivant(request, "/relances/")
    if request.method == "POST":
        if "supprimer" in request.POST and a:
            a.delete()
            messages.success(request, _("Relance supprimée."))
            return redirect(retour)
        if form.is_valid():
            nouvelle = form.save(commit=False)
            if not nouvelle.responsable_id:
                nouvelle.responsable = request.user
            nouvelle.save()
            messages.success(request, _("Relance enregistrée."))
            return redirect(retour)
    return render(request, "commercial/relance_formulaire.html", {
        "relance": a, "form": form, "titre": _("Modifier la relance") if a else _("Nouvelle relance"),
        "retour": retour, "supprimable": bool(a), "fil": [(_("Relances"), "/relances/")]})


# --- Pistes ------------------------------------------------------------------

@ecran
def pistes_liste(request):
    statut = request.GET.get("statut", "ouvertes")
    base = Piste.objects.select_related("client").prefetch_related("opportunites")
    filtres = {
        "ouvertes": base.exclude(statut=Piste.Statut.ECARTEE).filter(opportunites__isnull=True),
        "nouvelle": base.filter(statut=Piste.Statut.NOUVELLE),
        "converties": base.filter(opportunites__isnull=False).distinct(),
        "ecartee": base.filter(statut=Piste.Statut.ECARTEE),
        "toutes": base,
    }
    noms = {"ouvertes": _("À traiter"), "nouvelle": _("Nouvelles"), "converties": _("Converties"),
            "ecartee": _("Écartées"), "toutes": _("Toutes")}
    onglets = [(k, noms[k], q.count()) for k, q in filtres.items()]
    liste = filtres.get(statut, filtres["ouvertes"]).order_by("-score", "-cree_le")
    return render(request, "commercial/pistes.html", {
        "pistes": liste, "onglets": onglets, "statut": statut})


@ecran
def piste_fiche(request, pk):
    p = get_object_or_404(Piste.objects.select_related("client", "responsable"), pk=pk)
    return render(request, "commercial/piste.html", {
        "p": p, "affaires": p.opportunites.select_related("etape"),
        "actions": p.activites.all(), "action_form": ActiviteRapideForm()})


@ecran
def piste_formulaire(request, pk=None):
    p = get_object_or_404(Piste, pk=pk) if pk else None
    form = PisteForm(request.POST or None, instance=p,
                     initial=None if p else {"responsable": request.user})
    if request.method == "POST":
        if "supprimer" in request.POST and p:
            p.delete()
            messages.success(request, _("Piste supprimée."))
            return redirect("pistes")
        if form.is_valid():
            p = form.save()
            messages.success(request, _("Piste enregistrée."))
            return redirect("piste", pk=p.pk)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": _("Modifier « %(p)s »") % {"p": p} if p else _("Nouvelle piste"),
        "retour": f"/pistes/{p.pk}/" if p else "/pistes/", "supprimable": bool(p),
        "fil": [(_("Pistes"), "/pistes/")]})


@ecran
@require_POST
def piste_convertir(request, pk):
    """Bouton « Convertir », ou piste glissée vers une étape du pipeline (paramètre « etape »)."""
    ajax = request.headers.get("x-requested-with") == "fetch"
    etape = None
    if request.POST.get("etape"):
        etape = get_object_or_404(Etape, pk=request.POST["etape"], nature=Etape.Nature.EN_COURS)
    with transaction.atomic():
        p = get_object_or_404(Piste.objects.select_for_update(), pk=pk)
        o = p.opportunites.first()  # double clic, ou piste déjà convertie par quelqu'un d'autre
        if o is None:
            o = p.convertir(request.user, etape)
            messages.success(request, _("Piste convertie : affaire ouverte pour %(nom)s.") % {"nom": o.client.nom})
    if ajax:
        return JsonResponse({"ok": True})
    return redirect("affaire", pk=o.pk)


# --- Propositions ------------------------------------------------------------

@ecran
def propositions_liste(request):
    statut = request.GET.get("statut", "")
    base = Proposition.objects.select_related("opportunite__client").prefetch_related("lignes")
    onglets = [("", _("Toutes"), base.count())] + [
        (k, v, base.filter(statut=k).count()) for k, v in Proposition.Statut.choices]
    liste = base.filter(statut=statut) if statut else base
    return render(request, "commercial/propositions.html", {
        "propositions": liste, "onglets": onglets, "statut": statut,
        "aujourdhui": timezone.localdate()})


@ecran
def proposition_formulaire(request, affaire_pk=None, pk=None):
    prop = get_object_or_404(Proposition, pk=pk) if pk else None
    o = prop.opportunite if prop else get_object_or_404(Opportunite, pk=affaire_pk)
    if prop and prop.statut != Proposition.Statut.BROUILLON:
        messages.error(request, _("Un devis envoyé ne se modifie plus : créer une nouvelle version."))
        return redirect("proposition", pk=prop.pk)
    form = PropositionForm(request.POST or None, instance=prop,
                           initial=None if prop else {"objet": o.intitule})
    lignes = LignesFormSet(request.POST or None, instance=prop or Proposition(opportunite=o),
                           prefix="lignes", form_kwargs={"cesu": o.client.cesu})
    if request.method == "POST" and form.is_valid() and lignes.is_valid():
        with transaction.atomic():
            nouvelle = form.save(commit=False)
            nouvelle.opportunite = o
            nouvelle.save()
            lignes.instance = nouvelle
            lignes.save()
        messages.success(request, _("Devis enregistré."))
        return redirect("proposition", pk=nouvelle.pk)
    catalogue = {p.pk: {"libelle": p.libelle, "prix": str(p.prix_unitaire), "recurrent": p.recurrent}
                 for p in Prestation.objects.filter(actif=True)}
    return render(request, "commercial/proposition_formulaire.html", {
        "form": form, "lignes": lignes, "o": o, "prop": prop, "catalogue": catalogue,
        # Frais de déplacement de la grille (TTC pour un particulier) : une ligne à ajouter par site du client.
        "trajets": [(s, s.prix_deplacement()) for s in o.client.sites.all()] if o.client.cesu else [],
        "catalogue_vide": not catalogue and not Article.objects.filter(actif=True).exists()})


@ecran
def proposition_fiche(request, pk):
    prop = get_object_or_404(Proposition.objects.select_related("opportunite__client",
                                                                "opportunite__contact"), pk=pk)
    return render(request, "commercial/proposition.html", {
        "prop": prop, "o": prop.opportunite, "remises": prop.lignes.exclude(remise=0).exists()})


@ecran
@require_POST
def proposition_statut(request, pk):
    prop = get_object_or_404(Proposition, pk=pk)
    statut = request.POST.get("statut")
    if statut not in Proposition.Statut.values:
        return redirect("proposition", pk=pk)
    if statut == Proposition.Statut.ENVOYEE and not prop.lignes.exists():
        messages.error(request, _("Ajouter au moins une ligne avant d'envoyer."))
        return redirect("proposition", pk=pk)
    o = prop.opportunite
    if statut == Proposition.Statut.ENVOYEE:
        marquer_envoyee(prop)
        messages.success(request, "Devis marqué envoyé. Relance prévue dans "
                                  f"{settings.RELANCE_PROPOSITION_JOURS} jours.")
    elif statut == Proposition.Statut.ACCEPTEE:
        marquer_acceptee(prop)
        messages.success(request, _("Devis accepté : affaire gagnée. La suite à préparer est sur la fiche."))
        return redirect("affaire", pk=o.pk)
    elif statut == Proposition.Statut.REFUSEE:
        return redirect("proposition_refus", pk=pk)
    else:
        prop.marquer(statut)
        messages.success(request, _("Devis : %(lower)s.") % {"lower": prop.get_statut_display().lower()})
    return redirect("proposition", pk=pk)


@ecran
def proposition_refus(request, pk):
    """Devis refusé : motif obligatoire, puis affaire perdue ou gardée en cours pour une autre version."""
    prop = get_object_or_404(Proposition.objects.select_related("opportunite__etape"), pk=pk)
    o = prop.opportunite
    if prop.statut != Proposition.Statut.ENVOYEE:
        messages.error(request, _("Seul un devis envoyé peut être refusé."))
        return redirect("proposition", pk=pk)
    ouverte = o.etape.nature == Etape.Nature.EN_COURS
    if request.method == "POST":
        motif = request.POST.get("motif_perte", "").strip()
        if motif:
            perdue = ouverte and request.POST.get("suite") == "perdue"
            marquer_refusee(prop, motif, perdue=perdue)
            messages.success(request, _("Devis refusé, affaire classée perdue.") if perdue else _("Devis refusé."))
            return redirect("affaire", pk=o.pk)
        messages.error(request, _("Indiquer pourquoi le devis est refusé."))
    autres = o.propositions.exclude(pk=prop.pk).filter(
        statut__in=[Proposition.Statut.BROUILLON, Proposition.Statut.ENVOYEE]).exists()
    return render(request, "commercial/perdue.html", {
        "o": o, "prop": prop, "ouverte": ouverte, "autres": autres,
        "motif": request.POST.get("motif_perte", "")})


@ecran
@require_POST
def proposition_dupliquer(request, pk):
    """Nouvelle version (brouillon) à partir d'une proposition existante."""
    ancienne = get_object_or_404(Proposition, pk=pk)
    with transaction.atomic():
        nouvelle = Proposition.objects.create(opportunite=ancienne.opportunite, objet=ancienne.objet,
                                              conditions=ancienne.conditions)
        for l in ancienne.lignes.all():
            l.pk = None
            l.proposition = nouvelle
            l.save()
    messages.success(request, _("Version %(version)s créée en brouillon.") % {"version": nouvelle.version})
    return redirect("proposition_modifier", pk=nouvelle.pk)


@ecran
def proposition_pdf(request, pk):
    """PDF du devis à la charte (sans les champs de signature)."""
    from django.http import HttpResponse

    from .pdf import pdf_devis

    prop = get_object_or_404(Proposition.objects.select_related("opportunite__client", "opportunite__contact"),
                             pk=pk)
    reponse = HttpResponse(pdf_devis(prop), content_type="application/pdf")
    reponse["Content-Disposition"] = f'inline; filename="Devis {prop.numero} v{prop.version}.pdf"'
    return reponse
