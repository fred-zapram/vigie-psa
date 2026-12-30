"""Écrans de facturation, sous /facturation/ (module Commercial)."""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.http import require_POST

from clients.models import Client
from commercial.models import Proposition
from espace.views import ecran, suivant
from integrations.base import ErreurConnecteur
from integrations.registre import actif

from . import contrats as recurrents
from . import inclus, services, tickets as cumul
from .forms import (ConditionsContratForm, EcheancierForm, FactureForm, LignesContratFormSet,
                    LignesFactureFormSet)
from .models import Echeancier, Facture, option_active
from django.utils.translation import gettext as _, gettext_lazy, ngettext


def _erreur(e):
    return " ".join(e.messages) if isinstance(e, ValidationError) else str(e)


def pennylane():
    return actif("pennylane")


ONGLETS = (
    ("a_emettre", gettext_lazy("À émettre")),
    ("brouillons", gettext_lazy("Brouillons Pennylane")),
    ("emises", gettext_lazy("Émises")),
    ("avoirs", gettext_lazy("Avoirs")),
    ("toutes", gettext_lazy("Toutes")),
)


@ecran
def liste(request):
    vue = request.GET.get("vue", "a_emettre")
    if vue not in dict(ONGLETS):
        vue = "a_emettre"
    base = Facture.objects.select_related("client", "contrat", "echeancier__proposition").prefetch_related("lignes")
    filtres = {
        "a_emettre": base.filter(statut__in=(Facture.Statut.A_EMETTRE, Facture.Statut.ERREUR)),
        "brouillons": base.filter(statut=Facture.Statut.BROUILLON),
        "emises": base.filter(statut=Facture.Statut.EMISE).exclude(genre=Facture.Genre.AVOIR),
        "avoirs": base.filter(genre=Facture.Genre.AVOIR).exclude(statut=Facture.Statut.ANNULEE),
        "toutes": base,
    }
    factures = filtres[vue]
    q = request.GET.get("q", "").strip()
    if q:
        factures = factures.filter(Q(numero__icontains=q) | Q(reference__icontains=q) | Q(objet__icontains=q)
                                   | Q(client__nom__icontains=q) | Q(client__code_client__icontains=q))
    # Un client employeur CESU n'a rien à facturer : ses devis acceptés ne sont pas « à facturer ».
    echeanciers = list(Echeancier.objects.filter(client__cesu=False).select_related("proposition", "client")
                       .prefetch_related("proposition__lignes", "factures__lignes"))
    a_emettre = [f for f in filtres["a_emettre"] if not f.bloquee_cesu]  # elles sont à abandonner
    dues = sum(len(e.periodes_a_facturer()) for e in echeanciers if e.actif)
    abonnements = [e for e in echeanciers if e.actif and e.mensuel_debut and e.total_mensuel]
    return render(request, "facturation/liste.html", {
        "vue": vue, "q": q, "factures": factures[:300],
        "onglets": [(k, lib, filtres[k].count()) for k, lib in ONGLETS],
        "montant_a_emettre": sum((f.total_ht for f in a_emettre), Decimal("0")),
        "nb_a_emettre": len(a_emettre),
        "nb_erreurs": sum(1 for f in a_emettre if f.statut == Facture.Statut.ERREUR),
        "reste_ponctuel": sum((e.reste_ponctuel for e in echeanciers), Decimal("0")),
        "recurrent": sum((e.total_mensuel for e in abonnements), Decimal("0")),
        "nb_abonnements": len(abonnements),
        "mensualites_dues": dues,
        "echeanciers": [e for e in echeanciers if e.reste_ponctuel or (e.actif and e.lignes_mensuelles)],
        "devis_a_facturer": Proposition.objects.filter(
            statut=Proposition.Statut.ACCEPTEE, echeancier__isnull=True, opportunite__client__cesu=False)
        .select_related("opportunite__client"),
        "pennylane": pennylane(),
        "tickets": _apercu_tickets(),
        "contrats_recurrents": recurrents.contrats_actifs(),
    })


def _apercu_tickets():
    """Indicateur de la liste : ce que les tickets du mois écoulé (et d'avant) attendent d'être facturés."""
    debut, fin = cumul.mois_precedent()
    resume = cumul.resume_du_mois(fin)
    return {"mois": debut, "nb_clients": len(resume), "total": sum((r["total_ht"] for r in resume), Decimal("0")),
            "problemes": any(r["problemes"] for r in resume)}


@ecran
def tickets(request):
    """Cumul mensuel : temps et déplacements des tickets à facturer, client par client."""
    debut, fin = cumul.lire_mois(request.GET.get("mois"))
    resume = cumul.resume_du_mois(fin)
    precedent = cumul.bornes_du_mois(debut - timedelta(days=1))[0]
    suivant = fin + timedelta(days=1)
    deja = (Facture.objects.filter(genre=Facture.Genre.TICKETS, periode_debut=debut)
            .exclude(statut=Facture.Statut.ANNULEE).select_related("client").prefetch_related("lignes"))
    articles = [settings.FACTURATION_ARTICLE_HEURE_DISTANCE, settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE]
    if settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER:
        articles.append(settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER)
    return render(request, "facturation/tickets.html", {
        "debut": debut, "fin": fin, "mois": cumul.nom_du_mois(debut), "resume": resume,
        "precedent": precedent, "suivant": suivant if suivant <= timezone.localdate() else None,
        "en_cours": fin >= timezone.localdate(),
        "total": sum((r["total_ht"] for r in resume), Decimal("0")),
        "nb_problemes": sum(1 for r in resume if r["problemes"]),
        "deja": deja, "pennylane": pennylane(), "decomptes": inclus.decomptes(debut, fin),
        "articles": [", ".join(articles[:-1]), articles[-1]],
    })


@ecran
@require_POST
def tickets_preparer(request):
    debut, fin = cumul.lire_mois(request.POST.get("mois"))
    retour = redirect(f"{reverse('facturation_tickets')}?mois={debut:%Y-%m}")
    if request.POST.get("client", "").isdigit():
        client = get_object_or_404(Client, pk=int(request.POST["client"]))
        try:
            f = cumul.preparer_facture(client, fin, request.user)
        except ValidationError as e:
            messages.error(request, _erreur(e))
            return retour
        messages.success(request, (_("Facture d'interventions de %(client)s préparée : relire puis émettre.") % {"client": client}))
        return redirect("facture", pk=f.pk)
    factures, erreurs = cumul.preparer_tout(fin, request.user)
    for e in erreurs:
        messages.error(request, e)
    messages.success(request, (ngettext("%(n)s facture d'interventions préparée.", "%(n)s factures d'interventions préparées.",
                                        len(factures)) % {"n": len(factures)}) if factures
                     else _("Aucune facture préparée."))
    return retour


@ecran
@require_POST
def ouvrir(request, prop_pk):
    prop = get_object_or_404(Proposition, pk=prop_pk)
    try:
        echeancier, cree = services.ouvrir_echeancier(prop)
    except ValidationError as e:
        messages.error(request, _erreur(e))
        return redirect("proposition", pk=prop.pk)
    if cree:
        messages.success(request, (_("Facturation du devis %(numero)s ouverte.") % {"numero": prop.numero}))
    return redirect("echeancier", pk=echeancier.pk)


@ecran
def echeancier(request, pk):
    e = get_object_or_404(Echeancier.objects.select_related("proposition__opportunite__client", "client"), pk=pk)
    form = EcheancierForm(request.POST or None, instance=e)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Échéancier enregistré."))
        return redirect("echeancier", pk=e.pk)
    factures = e.factures.prefetch_related("lignes").select_related("facture_origine").order_by("date", "pk")
    return render(request, "facturation/echeancier.html", {
        "e": e, "prop": e.proposition, "o": e.proposition.opportunite, "form": form, "factures": factures,
        "periodes": e.periodes_a_facturer(), "pennylane": pennylane(),
        "acompte_possible": not e.client.cesu and e.total_ponctuel_devis > 0 and not e.facture_finale and e.pourcentage_acomptes < 100,
        "solde_possible": not e.client.cesu and bool(e.lignes_ponctuelles) and not e.facture_finale,
        "acomptes_non_emis": e.acomptes.exclude(statut=Facture.Statut.EMISE).exists(),
        "pourcentage_propose": min(e.acompte_pourcentage or Decimal("30"), 100 - e.pourcentage_acomptes),
    })


@ecran
@require_POST
def preparer(request, pk):
    """Prépare une facture d'acompte, de solde, ou les mensualités dues de cet échéancier."""
    e = get_object_or_404(Echeancier, pk=pk)
    quoi = request.POST.get("quoi")
    try:
        if quoi == "acompte":
            try:
                pct = Decimal(request.POST.get("pourcentage", "").replace(",", ".") or e.acompte_pourcentage)
            except InvalidOperation:
                raise ValidationError(_("Pourcentage illisible."))
            f = services.preparer_acompte(e, pct, request.user)
        elif quoi == "solde":
            f = services.preparer_solde(e, request.user)
        elif quoi == "mensualites":
            with transaction.atomic():
                creees = [services.preparer_mensualite(e, d, fin, request.user) for d, fin in e.periodes_a_facturer()]
            messages.success(request, (ngettext("%(n)s mensualité préparée.", "%(n)s mensualités préparées.", len(creees)) % {"n": len(creees)}) if creees
                             else _("Aucune mensualité due pour l'instant."))
            return redirect("echeancier", pk=e.pk)
        else:
            return redirect("echeancier", pk=e.pk)
    except ValidationError as err:
        messages.error(request, _erreur(err))
        return redirect("echeancier", pk=e.pk)
    messages.success(request, (_("%(get_genre_display)s préparée : relire puis émettre dans Pennylane.") % {"get_genre_display": f.get_genre_display()}))
    return redirect("facture", pk=f.pk)


@ecran
@require_POST
def mensualites(request):
    """Prépare les mensualités dues de tous les échéanciers actifs (sans rien envoyer)."""
    try:
        creees = services.generer_mensualites(utilisateur=request.user)
    except ValidationError as e:
        messages.error(request, _erreur(e))
        creees = []
    messages.success(request, (ngettext("%(n)s mensualité préparée.", "%(n)s mensualités préparées.", len(creees)) % {"n": len(creees)}) if creees
                     else _("Aucune mensualité due pour l'instant."))
    return redirect("/facturation/?vue=a_emettre")


@ecran
def facture(request, pk):
    f = get_object_or_404(Facture.objects.select_related("echeancier__proposition__opportunite", "client",
                                                         "facture_origine"), pk=pk)
    document = None
    if f.pennylane_id:
        from integrations_pennylane.models import Document
        document = Document.objects.filter(genre=Document.Genre.FACTURE, pennylane_id=f.pennylane_id).first()
    return render(request, "facturation/facture.html", {
        "f": f, "e": f.echeancier, "prop": f.proposition, "document": document,
        "saisies": (f.saisies_temps.select_related("ticket", "intervenant").order_by("date", "id")
                    if f.genre == Facture.Genre.TICKETS else None),
        "pennylane": pennylane(), "avoirs": f.avoirs.exclude(statut=Facture.Statut.ANNULEE),
        "par_taux": _par_taux(f)})


def _par_taux(f):
    from .models import TAUX_TVA, arrondi
    bases = {}
    for l in f.lignes.all():
        bases[l.taux_tva] = bases.get(l.taux_tva, Decimal("0")) + l.total
    return [(TAUX_TVA.get(code, (0, code))[1], base, arrondi(base * TAUX_TVA.get(code, (Decimal("0"),))[0]))
            for code, base in bases.items()]


@ecran
def facture_modifier(request, pk):
    f = get_object_or_404(Facture, pk=pk)
    if not f.modifiable:
        messages.error(request, _("Facture déjà dans Pennylane : elle ne se modifie plus ici."))
        return redirect("facture", pk=f.pk)
    form = FactureForm(request.POST or None, instance=f)
    lignes = LignesFactureFormSet(request.POST or None, instance=f, prefix="lignes")
    if request.method == "POST" and form.is_valid() and lignes.is_valid():
        with transaction.atomic():
            form.save()
            lignes.save()
        messages.success(request, _("Facture enregistrée."))
        return redirect("facture", pk=f.pk)
    return render(request, "facturation/facture_formulaire.html", {"f": f, "form": form, "lignes": lignes})


@ecran
@require_POST
def facture_action(request, pk):
    f = get_object_or_404(Facture.objects.select_related("echeancier", "client"), pk=pk)
    action = request.POST.get("action")
    try:
        if action == "annuler":
            services.annuler(f)
            messages.success(request, _("Facture abandonnée (elle n'était pas encore dans Pennylane)."))
        elif action == "avoir":
            avoir = services.preparer_avoir(f, request.user)
            messages.success(request, _("Avoir préparé : relire puis émettre dans Pennylane."))
            return redirect("facture", pk=avoir.pk)
        elif action in ("brouillon", "emettre", "finaliser"):
            c = pennylane()
            if c is None:
                raise ErreurConnecteur(_("Pennylane n'est pas activé (Réglages › Intégrations)."))
            from integrations_pennylane import services as pl
            from integrations_pennylane.views import _journaliser
            libelle = (_("Facture %(reference)s") % {"reference": f.reference})
            try:
                if action == "finaliser":
                    pl.finaliser_facture(c.api(), f)
                else:
                    pl.emettre_facture(c.api(), f, finaliser=action == "emettre",
                                       creer_client=bool(c.reglage("envoi_auto_clients", True)))
            except ErreurConnecteur as e:
                _journaliser(c, "envoi_facture", libelle, request.user, False, str(e))
                raise
            f.refresh_from_db()
            _journaliser(c, "envoi_facture", libelle, request.user, True,
                         f"{f.get_statut_display()}{f' n° {f.numero}' if f.numero else ''}.")
            if f.statut == Facture.Statut.EMISE:
                messages.success(request, (_("Facture n° %(valeur)s émise dans Pennylane. « Envoyer au client » l'envoie depuis votre boîte, PDF joint.") % {"valeur": f.numero or '…'}))
            else:
                messages.success(request, _("Brouillon créé dans Pennylane : le relire là-bas, puis « Finaliser »."))
    except (ValidationError, ErreurConnecteur) as e:
        messages.error(request, _erreur(e))
    return redirect("facture", pk=f.pk)


@ecran
@require_POST
def forfait_preparer(request, pk):
    """Facture d'un forfait d'assistance à distance (client employeur CESU)."""
    from clients.models import Contrat
    contrat = get_object_or_404(Contrat.objects.select_related("client"), pk=pk)
    try:
        facture = services.preparer_forfait(contrat, request.user)
    except ValidationError as e:
        messages.error(request, _erreur(e))
        return redirect("contrat_modifier", pk=contrat.pk)
    messages.success(request, _("Facture du forfait préparée : la relire, puis l'émettre dans Pennylane."))
    return redirect("facture", pk=facture.pk)


# --- Contrats récurrents (option « contrats_recurrents ») --------------------------------------

def _option_contrats():
    from django.http import Http404
    if not recurrents.contrats_actifs():
        raise Http404("Option contrats_recurrents non activée.")


@ecran
def contrats(request):
    """Échéances de contrats dues, écarts avec le parc, contrats à résilier bientôt."""
    _option_contrats()
    dus = recurrents.a_facturer()
    from .models import ConditionsContrat
    return render(request, "facturation/contrats.html", {
        "dus": dus, "nb_sans_ecart": sum(len(p) for _, p, e in dus if not e),
        "nb_ecarts": sum(1 for _, _, e in dus if e),
        "a_echeance": recurrents.a_echeance(),
        "conditions": ConditionsContrat.objects.select_related("contrat__client").prefetch_related("lignes")
                      .order_by("contrat__client__nom"),
        "controle": option_active("controle_parc")})


@ecran
def contrat(request, pk):
    """Conditions de facturation d'un contrat : périodicité, engagement, lignes, arrondis, parc."""
    _option_contrats()
    from clients.models import Contrat
    c = get_object_or_404(Contrat.objects.select_related("client"), pk=pk)
    conditions = recurrents.ouvrir_conditions(c)
    controle = option_active("controle_parc")
    form = ConditionsContratForm(request.POST or None, instance=conditions, controle_parc=controle)
    lignes = LignesContratFormSet(request.POST or None, instance=conditions, prefix="lignes",
                                  form_kwargs={"utilisateur": request.user},
                                  queryset=conditions.lignes.select_related("article").prefetch_related("suspensions"))
    if request.method == "POST" and form.is_valid() and lignes.is_valid():
        with transaction.atomic():
            form.save()
            lignes.save()
        messages.success(request, "Conditions du contrat enregistrées.")
        return redirect("facturation_contrat", pk=c.pk)
    from commandes.models import BonCommande
    # Une commande dont toutes les lignes mensuelles sont déjà au contrat n'est plus proposée.
    repris = set(conditions.lignes.values_list("libelle", flat=True))
    bons = [b for b in BonCommande.objects.filter(client=c.client).prefetch_related("lignes").order_by("-cree_le")
            if any(l.recurrent and l.libelle not in repris for l in b.lignes.all())]
    return render(request, "facturation/contrat.html", {
        "c": c, "conditions": conditions, "form": form, "lignes": lignes, "controle": controle,
        "comparaison": recurrents.comparaison(conditions) if controle else [],
        "ecarts": recurrents.ecarts(conditions), "dues": conditions.periodes_a_facturer(),
        "echeance": conditions.echeance_engagement(), "resiliation": conditions.resiliation(),
        "sans_engagement": conditions.engagement_termine(),
        "factures": c.factures_psa.select_related("client").prefetch_related("lignes"), "bons": bons,
        "lignes_contrat": list(conditions.lignes.select_related("article")
                               .prefetch_related("suspensions", "revisions__par")),
        "aujourdhui": timezone.localdate(), "statuts": conditions.compte_statuts(),
        "pauses_lignes": any(l.suspension_en_cours() for l in conditions.lignes.prefetch_related("suspensions")),
        "prochaine": conditions.prochaine_facturation()})


def _date_effet(request):
    from django.utils.dateparse import parse_date
    texte = request.POST.get("date") or ""
    try:
        jour = parse_date(texte) if texte else timezone.localdate()
    except ValueError:
        jour = None
    if jour is None:
        raise ValidationError("Date d'effet invalide.")
    return jour


def _avertir_factures(factures):
    return _("Échéance(s) déjà préparée(s) sur cette période, non modifiée(s) : %(factures)s. "
             "Faire un avoir si elles ont été émises.") % {
                 "factures": ", ".join(f.numero or f.reference for f in factures)}


@ecran
@require_POST
def contrat_etat(request, pk):
    """Suspend tout le contrat (motif et date d'effet) ou le remet en service. Sans option requise."""
    from clients.models import Contrat
    c = get_object_or_404(Contrat, pk=pk)
    try:
        jour = _date_effet(request)
        if request.POST.get("action") == "suspendre":
            s = recurrents.suspendre_contrat(c, jour, request.POST.get("motif"), request.user)
            messages.success(request, _("Contrat suspendu à partir du %(date)s : %(motif)s.") % {
                "date": date_format(s.du, "SHORT_DATE_FORMAT"), "motif": s.motif})
            factures = recurrents.deja_facture_apres(c, jour)
            if factures:
                messages.warning(request, _avertir_factures(factures))
        elif request.POST.get("action") == "reprendre":
            pause = recurrents.reprendre_contrat(c, jour)
            messages.success(request, _("Contrat remis en service le %(date)s.") % {
                "date": date_format(jour, "SHORT_DATE_FORMAT")} if pause else _("Suspension annulée : elle n'a pas eu lieu."))
    except ValidationError as e:
        messages.error(request, _erreur(e))
    return redirect(suivant(request, reverse("contrat_modifier", args=[c.pk])))


@ecran
@require_POST
def contrat_action(request, pk):
    _option_contrats()
    from clients.models import Contrat
    c = get_object_or_404(Contrat, pk=pk)
    conditions = recurrents.ouvrir_conditions(c)
    action = request.POST.get("action")
    ligne_cible = None
    if request.POST.get("cible"):  # boutons de la liste des services : « suspendre:12 », « reprendre: »…
        action, _sep, ligne_cible = request.POST["cible"].partition(":")
    try:
        if action in ("preparer", "forcer"):
            with transaction.atomic():
                creees = [recurrents.preparer_echeance(conditions, d, f, fr, request.user, forcer=action == "forcer")
                          for d, f, fr in conditions.periodes_a_facturer()]
            messages.success(request, f"{len(creees)} échéance(s) préparée(s) : relire puis émettre dans Pennylane."
                             if creees else "Aucune échéance due pour l'instant.")
        elif action == "aligner":
            changees = recurrents.aligner_sur_parc(conditions)
            messages.success(request, f"{len(changees)} ligne(s) alignée(s) sur le parc." if changees
                             else "Les quantités correspondent déjà au parc.")
        elif action in ("suspendre", "reprendre", "fermer"):
            jour = _date_effet(request)
            ligne = ligne_cible or request.POST.get("ligne") or None
            if action == "suspendre":
                faites = recurrents.suspendre(conditions, jour, ligne, request.POST.get("motif", ""), request.user)
                texte = f"suspendue{'s' if len(faites) > 1 else ''} à partir du {jour:%d/%m/%Y}"
                effet = jour
            elif action == "reprendre":
                faites = recurrents.reprendre(conditions, jour, ligne)
                texte = f"remise{'s' if len(faites) > 1 else ''} en service le {jour:%d/%m/%Y}"
                effet = jour
            else:
                faites = recurrents.fermer(conditions, jour, ligne)
                texte = f"fermée{'s' if len(faites) > 1 else ''} après le {jour:%d/%m/%Y}"
                effet = jour + timedelta(days=1)
            noms = ", ".join(f"« {l} »" for l in faites)
            messages.success(request, f"{noms} {texte}.")
            factures = recurrents.deja_facture_apres(c, effet)
            if factures and action != "reprendre":
                messages.warning(request, _avertir_factures(factures))
        elif action == "rouvrir":
            l = recurrents.rouvrir(conditions, ligne_cible or request.POST.get("ligne"))
            messages.success(request, f"« {l} » rouverte : elle suit de nouveau la fin du contrat.")
        elif action == "renouveler":
            nouvelle = conditions.renouveler()
            messages.success(request, f"Contrat renouvelé : prochaine échéance le {nouvelle:%d/%m/%Y}.")
        elif action == "commande":
            from commandes.models import BonCommande
            bon = get_object_or_404(BonCommande, pk=request.POST.get("bon"))
            creees = recurrents.reprendre_commande(conditions, bon)
            messages.success(request, f"{len(creees)} ligne(s) reprise(s) du bon de commande {bon.numero}.")
    except ValidationError as e:
        messages.error(request, _erreur(e))
    return redirect("facturation_contrat", pk=c.pk)


@ecran
@require_POST
def contrats_preparer(request):
    """Prépare les échéances dues des contrats sans écart avec le parc."""
    _option_contrats()
    creees, alertes = recurrents.generer_echeances(utilisateur=request.user)
    for a in alertes:
        messages.warning(request, a)
    messages.success(request, f"{len(creees)} échéance(s) de contrat préparée(s)." if creees
                     else "Aucune échéance préparée.")
    return redirect("facturation_contrats")
