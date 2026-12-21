"""Tickets récurrents : ce qui revient à date fixe (mot de passe à renouveler, sauvegarde à vérifier…).

L'ouverture se fait dans support/automatismes.py, toutes les 15 minutes."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from espace.views import ecran

from .forms import TicketRecurrentForm
from .models import TicketRecurrent


@ecran
def recurrents(request):
    liste = TicketRecurrent.objects.select_related("client", "assigne", "dernier_ticket")
    return render(request, "support/recurrents.html", {"recurrents": liste})


@ecran
def formulaire(request, pk=None):
    instance = get_object_or_404(TicketRecurrent, pk=pk) if pk else None
    form = TicketRecurrentForm(request.POST or None, instance=instance, utilisateur=request.user)
    if request.method == "POST" and form.is_valid():
        if not instance:
            form.instance.cree_par = request.user
        r = form.save()
        messages.success(request, _("Ticket récurrent enregistré : %(frequence)s, prochain le %(date)s.") % {
            "frequence": r.frequence, "date": date_format(r.prochain_le, "SHORT_DATE_FORMAT")})
        return redirect("support_recurrents")
    return render(request, "support/recurrent_formulaire.html", {"form": form, "instance": instance})


@ecran
@require_POST
def basculer(request, pk):
    """Met en pause ou reprend. À la reprise, les dates passées pendant la pause ne sont pas rattrapées."""
    r = get_object_or_404(TicketRecurrent, pk=pk)
    r.actif = not r.actif
    if r.actif:
        r.programmer()
        messages.success(request, _("« %(sujet)s » reprend : prochain ticket le %(date)s.") % {
            "sujet": r.sujet, "date": date_format(r.prochain_le, "SHORT_DATE_FORMAT")})
    else:
        messages.success(request, _("« %(sujet)s » est en pause.") % {"sujet": r.sujet})
    r.save(update_fields=["actif", "prochain_le"])
    return redirect("support_recurrents")


@ecran
@require_POST
def supprimer(request, pk):
    r = get_object_or_404(TicketRecurrent, pk=pk)
    r.delete()
    messages.success(request, _("« %(sujet)s » ne reviendra plus. Les tickets déjà ouverts restent.") % {"sujet": r.sujet})
    return redirect("support_recurrents")
