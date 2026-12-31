"""Écrans « Envoyer par e-mail » du devis (/propositions/), de la facture (/facturation/) et de la relance
(/relances/), module Commercial ; boîtes d'envoi, partagées (Réglages) et personnelles (Mon profil)."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from commercial.models import Activite, Proposition
from droits.modules import peut
from droits.views import administrateur
from espace.views import ecran, suivant
from facturation.models import Facture

from . import boites, services, signature
from .forms import BoitePartageeForm, BoitePersonnelleForm, EnvoiDevisForm, EnvoiForm
from .models import BoiteEnvoi, Envoi
from django.utils.translation import gettext as _
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST


def _erreur(e):
    return " ".join(e.messages) if isinstance(e, ValidationError) else str(e)


def _boite(form):
    """Réglage de la boîte proposée, à afficher."""
    if form.defaut is None:
        return {"adresse": "", "copie_envoyes": False, "aucune": True, "alerte": _(
            "Aucune boîte d'envoi ne vous est ouverte. Ajoutez la vôtre dans Mon profil, ou demandez à un "
            "administrateur l'accès à une boîte partagée.")}
    return services.etat_reglage(form.defaut)


def _initial(destinataire, objet, corps):
    return {"a": destinataire, "objet": objet, "message": corps}


@ecran
def devis(request, pk):
    prop = get_object_or_404(Proposition.objects.select_related("opportunite__client", "opportunite__contact"),
                             pk=pk)
    if not prop.lignes.exists():
        messages.error(request, _("Ajouter au moins une ligne avant d'envoyer le devis."))
        return redirect("proposition", pk=pk)
    form = EnvoiDevisForm(request.POST or None, user=request.user)
    reglage = _boite(form)
    form.initial = _initial(services.destinataire(prop)[1], *services.message_devis(prop))
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            pieces = services.pieces_devis(prop, avec_annexes=d["annexes"])
            trace = services.envoyer(genre=Envoi.Genre.DEVIS, client=prop.opportunite.client, a=d["a"],
                                     copie=d["copie"], objet=d["objet"], corps=d["message"], pieces=pieces,
                                     user=request.user, proposition=prop, boite=d["de"], signature=d["signature"])
        except ValidationError as e:
            messages.error(request, _erreur(e))
        else:
            brouillon = prop.statut == Proposition.Statut.BROUILLON
            services.apres_envoi_devis(prop, trace, request.user)
            messages.success(request, (_("Devis %(numero)s envoyé à %(destinataires)s.") % {"numero": prop.numero, "destinataires": trace.destinataires})
                             + (_(" Il passe « envoyé », relance programmée.") if brouillon else ""))
            return redirect("proposition", pk=pk)
    return render(request, "envois/formulaire.html", {
        "form": form, "genre": "devis", "titre": (_("Envoyer le devis %(numero)s") % {"numero": prop.numero}),
        "prop": prop, "client": prop.opportunite.client, "reglage": reglage,
        "pieces": [(_("Devis %(numero)s v%(version)s.pdf") % {"numero": prop.numero, "version": prop.version})],
        "brouillon": prop.statut == Proposition.Statut.BROUILLON,
        "envois": prop.envois.all()[:10]})


@ecran
def facture(request, pk):
    f = get_object_or_404(Facture.objects.select_related("echeancier__proposition__opportunite__client",
                                                         "client", "facture_origine"), pk=pk)
    raison = services.raison_facture_non_envoyable(f)
    if raison:
        messages.error(request, raison)
        return redirect("facture", pk=pk)
    form = EnvoiForm(request.POST or None, user=request.user)
    reglage = _boite(form)
    form.initial = _initial(services.destinataire_facture(f)[1], *services.message_facture(f))
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            pieces = services.pieces_facture(f)
            trace = services.envoyer(genre=Envoi.Genre.FACTURE, client=f.client, a=d["a"], copie=d["copie"],
                                     objet=d["objet"], corps=d["message"], pieces=pieces, user=request.user,
                                     facture=f, boite=d["de"], signature=d["signature"])
        except ValidationError as e:
            messages.error(request, _erreur(e))
        else:
            services.apres_envoi_facture(f, trace, request.user)
            messages.success(request, ((_("Avoir n° %(numero)s envoyé à %(destinataires)s.") if f.est_avoir
                               else _("Facture n° %(numero)s envoyée à %(destinataires)s."))
                              % {"numero": f.numero, "destinataires": trace.destinataires}))
            return redirect("facture", pk=pk)
    nom = _("l'avoir") if f.est_avoir else _("la facture")
    return render(request, "envois/formulaire.html", {
        "form": form, "genre": "facture", "titre": (_("Envoyer %(nom)s n° %(numero)s") % {"nom": nom, "numero": f.numero}), "f": f,
        "client": f.client, "reglage": reglage,
        "pieces": [f"{'Avoir' if f.est_avoir else 'Facture'} {f.numero}.pdf"],
        "envois": f.envois.all()[:10]})


@ecran
def relance(request, pk):
    """Écrire le mail d'une relance de type « Mail » : une fois parti, la relance est cochée."""
    a = get_object_or_404(Activite.objects.select_related("client", "opportunite__client", "opportunite__contact",
                                                          "piste"), pk=pk)
    retour = suivant(request, "/relances/")
    if a.type != Activite.Type.MAIL or a.fait:
        messages.info(request, _("Ce mail est déjà marqué comme fait.") if a.fait
                      else _("Cette relance n'est pas un mail."))
        return redirect(retour)
    form = EnvoiForm(request.POST or None, user=request.user)
    reglage = _boite(form)
    form.initial = _initial(services.adresse_relance(a), *services.message_relance(a))
    # Un brouillon préparé avec sa signature n'en reçoit pas une seconde.
    form.initial["signature"] = not signature.deja_signe(form.initial["message"], request.user)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            trace = services.envoyer(genre=Envoi.Genre.RELANCE, client=a.client, a=d["a"], copie=d["copie"],
                                     objet=d["objet"], corps=d["message"], pieces=[], user=request.user,
                                     activite=a, boite=d["de"], signature=d["signature"])
        except ValidationError as e:
            messages.error(request, _erreur(e))
        else:
            services.apres_envoi_relance(a, trace)
            messages.success(request, _("Mail envoyé à %(destinataires)s. La relance est faite.")
                             % {"destinataires": trace.destinataires})
            return redirect(retour)
    return render(request, "envois/formulaire.html", {
        "form": form, "genre": "relance", "titre": _("Écrire le mail"), "a": a, "client": a.client,
        "reglage": reglage, "retour": retour, "envois": a.envois.all()[:10]})


# --- Boîtes d'envoi --------------------------------------------------------------------------------

def _boite_formulaire(request, form, ligne, retour, fil, aide):
    """Formulaire commun : enregistrer ou supprimer une boîte dont l'accès est déjà vérifié."""
    if request.method == "POST":
        if "supprimer" in request.POST and ligne:
            ligne.delete()
            messages.success(request, _("Boîte %(adresse)s retirée.") % {"adresse": ligne.adresse})
            return redirect(retour)
        if form.is_valid():
            boite = form.save()
            messages.success(request, _("Boîte %(adresse)s enregistrée.") % {"adresse": boite.adresse})
            if form.images_perdues:
                messages.warning(request, _("Des images de la signature ont été retirées : elles pointaient vers votre "
                                            "ordinateur ou un autre mail. Utilisez une adresse https."))
            return redirect(retour)
    return render(request, "espace/formulaire.html", {
        "form": form, "titre": ligne.adresse if ligne else _("Ajouter une boîte d'envoi"),
        "retour": retour, "supprimable": bool(ligne), "fil": fil, "aide": aide})


@administrateur
def boites_partagees(request):
    serveur = boites.du_serveur()
    return render(request, "envois/boites.html", {
        "partagees": BoiteEnvoi.objects.filter(proprietaire=None).prefetch_related("personnes"),
        "personnelles": BoiteEnvoi.objects.exclude(proprietaire=None).select_related("proprietaire"),
        "serveur": None if serveur is None or boites.serveur_remplacee() else serveur})


@administrateur
@sensitive_post_parameters("mot_de_passe")
def boite_partagee(request, pk=None):
    ligne = get_object_or_404(BoiteEnvoi, pk=pk, proprietaire=None) if pk else None
    initial = {} if ligne else {"adresse": request.GET.get("adresse", ""), "personnes": [request.user.pk]}
    form = BoitePartageeForm(request.POST or None, instance=ligne, user=request.user, initial=initial)
    return _boite_formulaire(request, form, ligne, "/reglages/boites-envoi/",
                             [(_("Boîtes d'envoi"), "/reglages/boites-envoi/")],
                             _("Le compte est essayé auprès du serveur de messagerie au moment d'enregistrer."))


@ecran
@sensitive_post_parameters("mot_de_passe")
def boite_personnelle(request, pk=None):
    if not peut(request, "commercial"):
        raise PermissionDenied
    ligne = get_object_or_404(BoiteEnvoi, pk=pk, proprietaire=request.user) if pk else None
    form = BoitePersonnelleForm(request.POST or None, instance=ligne, user=request.user,
                                initial={} if ligne else {"adresse": request.user.email})
    return _boite_formulaire(request, form, ligne, "/preferences/profil/",
                             [(_("Mon profil"), "/preferences/profil/")],
                             _("Vous seul écrirez depuis cette boîte. Le compte est essayé auprès du serveur de "
                               "messagerie au moment d'enregistrer."))


@ecran
@require_POST
def signature_apercu(request):
    """Signature nettoyée : `code` pour l'éditeur, `html` telle qu'elle partira pour l'aperçu du code collé."""
    if not peut(request, "commercial"):
        raise PermissionDenied
    code = signature.nettoyer(request.POST.get("html", ""))
    boite = boites.Boite(cle="", adresse="", signature_format="html", signature=code)
    return JsonResponse({"code": code, "html": signature.rendre(request.user, boite)[1]})
