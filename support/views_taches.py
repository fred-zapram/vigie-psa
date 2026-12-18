"""Tâches de ticket : petites actions à faire pour un ticket (« vérifier la mise à jour »,
« retirer la licence VPN »…), pour soi ou un collègue, avec une échéance.

Distinctes des tâches de projet (module Projets) : elles vivent sur le ticket, se cochent une fois
faites et ne sont jamais montrées au client. Écran « Tâches » du menu Support : celles de chacun.
"""
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from espace.views import ecran, suivant

from . import notifications, services
from .forms import TacheTicketForm, equipe
from .models import TacheTicket, Ticket


def _ancre(numero):
    return reverse("ticket", args=[numero]) + "#taches"


def _retour(request, tache):
    return redirect(suivant(request, _ancre(tache.ticket.numero)))


def _pour(tache):
    return services.nom(tache.assigne) if tache.assigne_id else _("personne")


@ecran
@require_POST
def ajouter(request, numero):
    t = get_object_or_404(Ticket, numero=numero)
    form = TacheTicketForm(request.POST, utilisateur=request.user)
    if not form.is_valid():
        messages.error(request, " ".join(e for erreurs in form.errors.values() for e in erreurs))
        return redirect(suivant(request, _ancre(numero)))
    with transaction.atomic():
        tache = form.save(commit=False)
        tache.ticket, tache.cree_par = t, request.user
        tache.save()
        texte = _("Tâche ajoutée : « %(titre)s », pour %(pour)s") % {"titre": tache.titre, "pour": _pour(tache)}
        if tache.echeance:
            texte += _(", à faire pour le %(date)s") % {"date": date_format(tache.echeance, "SHORT_DATE_FORMAT")}
        services.evenement(t, texte + ".", request.user)
        if tache.assigne_id and tache.assigne_id != request.user.pk:
            transaction.on_commit(lambda: notifications.tache_ticket(tache, request.user))
    messages.success(request, _("Tâche ajoutée."))
    return _retour(request, tache)


@ecran
@require_POST
def basculer(request, pk):
    """Coche ou décoche la tâche."""
    tache = get_object_or_404(TacheTicket.objects.select_related("ticket"), pk=pk)
    if tache.faite:
        tache.faite_le, tache.faite_par = None, None
        texte = _("Tâche rouverte : « %(titre)s ».")
    else:
        tache.faite_le, tache.faite_par = timezone.now(), request.user
        texte = _("Tâche faite : « %(titre)s ».")
    tache.save(update_fields=["faite_le", "faite_par"])
    services.evenement(tache.ticket, texte % {"titre": tache.titre}, request.user)
    return _retour(request, tache)


@ecran
@require_POST
def modifier(request, pk):
    tache = get_object_or_404(TacheTicket.objects.select_related("ticket", "assigne"), pk=pk)
    avant = tache.assigne_id
    form = TacheTicketForm(request.POST, instance=tache)
    if not form.is_valid():
        messages.error(request, " ".join(e for erreurs in form.errors.values() for e in erreurs))
        return _retour(request, tache)
    with transaction.atomic():
        tache = form.save()
        if tache.assigne_id != avant:
            services.evenement(tache.ticket, _("Tâche « %(titre)s » confiée à %(pour)s.") % {
                "titre": tache.titre, "pour": _pour(tache)}, request.user)
            if tache.assigne_id and tache.assigne_id != request.user.pk:
                transaction.on_commit(lambda: notifications.tache_ticket(tache, request.user))
    messages.success(request, _("Tâche modifiée."))
    return _retour(request, tache)


@ecran
@require_POST
def supprimer(request, pk):
    tache = get_object_or_404(TacheTicket.objects.select_related("ticket"), pk=pk)
    services.evenement(tache.ticket, _("Tâche supprimée : « %(titre)s ».") % {"titre": tache.titre}, request.user)
    tache.delete()
    messages.success(request, _("Tâche supprimée."))
    return _retour(request, tache)


VUES = ("miennes", "toutes", "faites")


@ecran
def taches(request):
    """Tâches de ticket : les miennes (par défaut), toutes celles de l'équipe, ou celles faites récemment."""
    vue = request.GET.get("vue") if request.GET.get("vue") in VUES else "miennes"
    base = TacheTicket.objects.select_related("ticket__client", "assigne", "faite_par")
    ouvertes = base.filter(faite_le__isnull=True)
    aujourdhui = timezone.localdate()
    agent = request.GET.get("agent", "")
    if vue == "faites":
        qs = base.filter(faite_le__gte=timezone.now() - timedelta(days=30)).order_by("-faite_le")[:200]
        groupes = [(_("Faites ces 30 derniers jours"), "", list(qs))] if qs else []
    else:
        qs = ouvertes.filter(assigne=request.user) if vue == "miennes" else ouvertes
        if vue == "toutes":
            if agent == "aucun":
                qs = qs.filter(assigne__isnull=True)
            elif agent.isdigit():
                qs = qs.filter(assigne_id=agent)
        rangs = {"retard": [], "jour": [], "semaine": [], "tard": [], "sans": []}
        for tache in qs:
            e = tache.echeance
            cle = ("sans" if not e else "retard" if e < aujourdhui else "jour" if e == aujourdhui
                   else "semaine" if (e - aujourdhui).days <= 7 else "tard")
            rangs[cle].append(tache)
        titres = {"retard": _("En retard"), "jour": _("Aujourd'hui"), "semaine": _("Dans les 7 jours"),
                  "tard": _("Plus tard"), "sans": _("Sans échéance")}
        groupes = [(titres[c], c, rangs[c]) for c in rangs if rangs[c]]
    recentes = base.filter(faite_le__gte=timezone.now() - timedelta(days=30))
    compte = {"miennes": ouvertes.filter(assigne=request.user).count(), "toutes": ouvertes.count(),
              "faites": recentes.count()}
    onglets = [("miennes", _("Les miennes"), compte["miennes"]), ("toutes", _("Toute l'équipe"), compte["toutes"]),
               ("faites", _("Faites (30 jours)"), compte["faites"])]
    return render(request, "support/taches.html", {
        "vue": vue, "onglets": onglets, "groupes": groupes, "agent": agent, "agents": equipe(),
        "nombre": sum(len(g[2]) for g in groupes)})
