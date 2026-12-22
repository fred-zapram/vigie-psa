"""Écrans Datto RMM : rattachement des sites aux clients, alertes en cours."""
from django.contrib import messages
from django.db.models import BooleanField, Count, ExpressionWrapper, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from clients.models import Client
from espace.views import ecran
from integrations.registre import connecteur
from parc.services import consolider_sans_echec

from .models import CODE, AlerteDatto, sites
from .rattachement import rattacher_tout_seul, reprendre_tickets
from django.utils.translation import gettext as _


@ecran
def sites_vue(request):
    vue = request.GET.get("vue", "")
    tous = sites().annotate(nb=Count("appareils_datto", distinct=True),
                            alertes=Count("alertes_datto", filter=Q(alertes_datto__resolue_le__isnull=True),
                                          distinct=True))
    filtres = {"": Q(), "a_rattacher": Q(client__isnull=True), "rattaches": Q(client__isnull=False)}
    noms = {"": _("Tous"), "a_rattacher": _("À rattacher"), "rattaches": _("Rattachés")}
    onglets = [(k, noms[k], tous.filter(f).count()) for k, f in filtres.items()]
    liste = tous.filter(filtres.get(vue, Q())).select_related("client").annotate(
        sans_client=ExpressionWrapper(Q(client__isnull=True), output_field=BooleanField())).order_by("-sans_client", "libelle")
    # Un suspect n'est pas proposé, sauf s'il est déjà choisi : sans lui, « Enregistrer » le détacherait.
    clients = Client.objects.filter(~Q(statut=Client.Statut.SUSPECT) | Q(pk__in=sites().filter(
        client__isnull=False).values("client"))).only("pk", "nom", "code_client").order_by("nom")
    return render(request, "integrations_datto/sites.html",
                  {"sites": liste, "clients": clients, "onglets": onglets, "vue": vue})


@ecran
@require_POST
def rattacher(request, pk):
    lien = get_object_or_404(sites(), pk=pk)
    ancien = lien.client
    if request.POST.get("auto"):
        # Retour au rattachement automatique, essayé tout de suite.
        lien.donnees = {k: v for k, v in (lien.donnees or {}).items() if k != "manuel"}
        rattacher_tout_seul(lien, connecteur(CODE))
        change = True
    else:
        valeur = request.POST.get("client") or ""
        lien.client = get_object_or_404(Client, pk=valeur) if valeur else None
        # « Enregistrer » sans avoir rien choisi n'est pas un choix : le site reste rattachable tout seul.
        change = bool(lien.client or ancien)
        if change:
            # Choix fait à la main : le rattachement automatique ne le remplace plus.
            lien.donnees = {**(lien.donnees or {}), "manuel": True}
    if change:
        lien.save(update_fields=["client", "donnees", "modifie_le"])
        reprendre_tickets(lien, ancien)
        touches = {c.pk for c in (ancien, lien.client) if c}
        if touches:
            consolider_sans_echec(touches)  # parc et contrats à jour sans attendre la prochaine synchronisation
    if lien.client:
        messages.success(request, (_("Site « %(libelle)s » rattaché à %(nom)s : ses appareils sont dans le parc du client, ses alertes ouvriront des tickets à son nom.") % {"libelle": lien.libelle, "nom": lien.client.nom}))
    elif ancien:
        messages.success(request, (_("Site « %(libelle)s » détaché.") % {"libelle": lien.libelle}))
    else:
        messages.info(request, (_("Site « %(libelle)s » : aucun client reconnu ni choisi.") % {"libelle": lien.libelle}))
    vue = request.POST.get("vue") or ""
    return redirect(reverse("datto_sites") + (f"?vue={vue}" if vue in ("a_rattacher", "rattaches") else ""))


@ecran
def alertes_vue(request):
    vue = request.GET.get("vue", "ouvertes")
    base = AlerteDatto.objects.select_related("site__client", "appareil", "ticket")
    filtres = {"ouvertes": Q(resolue_le__isnull=True), "sans_ticket": Q(resolue_le__isnull=True, ticket__isnull=True),
               "resolues": Q(resolue_le__isnull=False)}
    noms = {"ouvertes": _("Ouvertes"), "sans_ticket": _("Sans ticket"), "resolues": _("Résolues")}
    onglets = [(k, noms[k], base.filter(f).count()) for k, f in filtres.items()]
    alertes = base.filter(filtres.get(vue, filtres["ouvertes"]))
    if vue == "resolues":
        alertes = alertes.order_by("-resolue_le")
    return render(request, "integrations_datto/alertes.html",
                  {"alertes": alertes[:200], "onglets": onglets, "vue": vue})
