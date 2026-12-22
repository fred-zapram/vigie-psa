"""Lien Mosyle d'un client et synchronisation de ce seul client (/integrations/mosyle/…).

L'accès (connecteur activé, module Support ouvert au compte) est contrôlé par integrations.middleware.
"""
import threading

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from clients.models import Client
from documentation import onepassword
from espace.views import ecran, suivant
from integrations.execution import en_cours, lancer
from integrations.registre import connecteur
from integrations.views import _en_fond

from . import cles, etats
from .api import URL_PAR_DEFAUT
from .forms import LienMosyleForm
from .models import CleMosyle, LienMosyle
from django.utils.translation import gettext as _


def _synchroniser(request, client):
    """Synchro « appareils » limitée à ce client, écrite au journal comme les autres."""
    c = connecteur("mosyle")
    c.limiter_a = client
    journal = lancer(c, "appareils", par=request.user)
    lien = LienMosyle.objects.filter(client=client).first()
    if journal.statut == "erreur" and not (lien and lien.en_erreur):
        messages.error(request, (_("Mosyle : %(message)s") % {"message": journal.message}))
    elif lien and lien.en_erreur:
        messages.error(request, (_("Mosyle : %(dernier_resultat)s") % {"dernier_resultat": lien.dernier_resultat}))
    elif lien:
        messages.success(request, (_("Mosyle : %(dernier_resultat)s") % {"dernier_resultat": lien.dernier_resultat}))


@ecran
@require_POST
def lien(request, pk):
    client = get_object_or_404(Client, pk=pk)
    instance = LienMosyle.objects.filter(client=client).first() or LienMosyle(client=client)
    if request.POST.get("retirer"):
        if instance.pk:
            instance.delete()
        client.appareils_mosyle.all().delete()
        messages.success(request, _("Lien Mosyle retiré, appareils effacés de la fiche."))
        return redirect(f"/clients/{client.pk}/infrastructure/#appareils")
    form = LienMosyleForm(request.POST, instance=instance)
    if not form.is_valid():
        messages.error(request, _("Lien Mosyle non enregistré : vérifiez les champs."))
        return redirect(f"/clients/{client.pk}/infrastructure/#appareils")
    form.save()
    _synchroniser(request, client)
    return redirect(f"/clients/{client.pk}/infrastructure/#appareils")


@ecran
@require_POST
def synchroniser_client(request, pk):
    client = get_object_or_404(Client, pk=pk, lien_mosyle__isnull=False)
    _synchroniser(request, client)
    return redirect(f"/clients/{client.pk}/infrastructure/#appareils")


# --- Clés API des clients --------------------------------------------------------------------
# L'écran ne lit que la base : 1Password et Mosyle ne sont appelés que par les boutons et les synchros.

@ecran
def cles_clients(request):
    toutes = etats.lignes()
    comptes = etats.compter(toutes)
    vue = request.GET.get("vue", "tous")
    if vue not in comptes:
        vue = "tous"
    q = (request.GET.get("q") or "").strip()
    affichees = [l for l in toutes if vue in ("tous", l["famille"])]
    if q:
        affichees = [l for l in affichees if q.lower() in f"{l['client'].nom} {l['client'].code_client}".lower()]
    noms = {"tous": _("Tous"), "connectes": _("Connectés"), "a_tester": _("À tester"), "a_corriger": _("À corriger"),
            "sans_cle": _("Sans clé"), "societe": _("Compte de la société")}
    c = connecteur("mosyle")
    derniere = c.integration.journal.filter(action="cles").exclude(fin=None).first()
    return render(request, "integrations_mosyle/cles.html", {
        "page": Paginator(affichees, 50).get_page(request.GET.get("page")), "vue": vue, "q": q,
        "onglets": [(k, noms[k], comptes[k]) for k in noms if k != "societe" or comptes[k]],
        "actif": c.actif, "onepassword": onepassword.actif(), "derniere": derniere, "lecture": en_cours(c, "cles"),
        "titre_element": f"{cles.TITRE} - {_('Nom du client')}"})


@ecran
@require_POST
def relire_cles(request):
    c = connecteur("mosyle")
    retour = redirect(suivant(request, "/integrations/mosyle/cles/"))
    if not c.actif:
        messages.error(request, _("Activez d'abord %(nom)s.") % {"nom": c.nom})
    elif en_cours(c, "cles"):
        messages.warning(request, _("La lecture des clés est déjà en cours."))
    elif getattr(settings, "INTEGRATIONS_SYNCHRO_EN_FOND", True):
        threading.Thread(target=_en_fond, args=("mosyle", "cles", request.user.pk), daemon=True).start()
        messages.success(request, _("Lecture des coffres lancée : rechargez la page dans un instant."))
    else:
        journal = lancer(c, "cles", par=request.user)
        (messages.error if journal.statut == "erreur" else messages.success)(request, journal.message)
    return retour


@ecran
@require_POST
def tester_cle(request, pk):
    client = get_object_or_404(cles.clients_suivis(), pk=pk)
    lien = getattr(client, "lien_mosyle", None)
    cle = cles.tester(client, url=connecteur("mosyle").reglage("url_api") or URL_PAR_DEFAUT,
                      element=lien.element_1password if lien else "")
    if cle.etat == CleMosyle.Etat.PRETE and cle.test == "ok":
        messages.success(request, f"{client} : {cle.test_message}")
    elif cle.etat == CleMosyle.Etat.PRETE:
        messages.error(request, f"{client} : {cle.test_message}")
    else:
        messages.warning(request, _("%(client)s : clé non testée (%(etat)s).") % {
            "client": client, "etat": cle.get_etat_display().lower()})
    return redirect(suivant(request, "/integrations/mosyle/cles/"))


@ecran
@require_POST
def relier_cle(request, pk):
    """Relie à son propre compte Mosyle un client dont la clé vient d'être acceptée."""
    client = get_object_or_404(Client, pk=pk, cle_mosyle__etat=CleMosyle.Etat.PRETE, cle_mosyle__test="ok")
    if LienMosyle.objects.filter(client=client).exists():
        messages.warning(request, _("%(client)s est déjà relié à Mosyle.") % {"client": client})
    else:
        LienMosyle.objects.create(client=client, mode=LienMosyle.Mode.DEDIE)
        _synchroniser(request, client)
    return redirect(suivant(request, "/integrations/mosyle/cles/"))
