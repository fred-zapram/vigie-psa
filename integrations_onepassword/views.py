"""Écrans 1Password (/integrations/onepassword/…), ouverts au module Documentation."""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from clients.models import Client
from espace.views import ecran, suivant
from integrations.registre import connecteur

from . import coffres, nomenclature as nom, sdk


@ecran
def nomenclature(request):
    return render(request, "integrations_onepassword/nomenclature.html", {
        "domaines": nom.DOMAINES, "roles": nom.ROLES, "champs_api": nom.CHAMPS_API, "lisez_moi": nom.TITRE_LISEZ_MOI,
        "exemple_dmg": nom.mot_de_passe_image("CU2611-0004-IDs"),
        "exemple_pdf": nom.mot_de_passe_copie_pdf("CU2611-0004-IDs")})


@ecran
@require_POST
def creer_coffre(request, pk):
    client = get_object_or_404(Client, pk=pk)
    retour = suivant(request, reverse("client", args=[client.pk]))
    if not client.code_client:
        messages.error(request, _("Ce client n'a pas encore de code client."))
        return redirect(retour)
    try:
        lien, cree, avertissements = coffres.creer(connecteur(coffres.CODE), client)
    except sdk.Erreur1Password as e:
        messages.error(request, _("Coffre non créé : %(m)s") % {"m": e})
        return redirect(retour)
    if cree:
        messages.success(request, _("Coffre « %(t)s » créé dans 1Password.") % {"t": lien.libelle})
    else:
        messages.success(request, _("Coffre « %(t)s » retrouvé dans 1Password et rattaché.") % {"t": lien.libelle})
    for a in avertissements:
        messages.warning(request, a)
    return redirect(retour)
