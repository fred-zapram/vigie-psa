"""« Mon profil » : photo (envoyée ou reprise du fournisseur d'identité) et nom affiché.

La photo est servie par photo(), aux seuls comptes connectés de l'équipe.
"""
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.http import Http404, HttpResponse, HttpResponseNotModified
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from . import connexion, methodes, photos

equipe = user_passes_test(lambda u: u.is_active and u.is_staff)


class FormulairePhoto(forms.Form):
    photo = forms.FileField(label=gettext_lazy("Photo"),
                            widget=forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp,image/gif"}))


class FormulaireNom(forms.Form):
    first_name = forms.CharField(label=gettext_lazy("Prénom"), max_length=150, required=False)
    last_name = forms.CharField(label=gettext_lazy("Nom"), max_length=150, required=False)


def fournisseur():
    """Nom du fournisseur d'identité à montrer, ou "" sans fournisseur."""
    if not settings.OIDC_ACTIVE:
        return ""
    return settings.PSA_NOM_FOURNISSEUR or _("votre fournisseur d'identité")


@equipe
def profil(request):
    user = request.user
    local = connexion.est_compte_local(user)
    form_nom = FormulaireNom(request.POST if request.POST.get("action") == "nom" else None,
                             initial={"first_name": user.first_name, "last_name": user.last_name})
    if local and form_nom.is_bound and form_nom.is_valid():
        user.first_name = form_nom.cleaned_data["first_name"].strip()
        user.last_name = form_nom.cleaned_data["last_name"].strip()
        user.save(update_fields=["first_name", "last_name"])
        messages.success(request, _("Nom enregistré."))
        return redirect("profil")
    p = photos.profil_de(user)
    return render(request, "comptes/profil.html", {
        "local": local, "form_nom": form_nom, "form_photo": FormulairePhoto(), "profil": p,
        "fournisseur": fournisseur() if not local else "",
        "api_authentik": _api_authentik(), "methodes": methodes.de(user) if local else ([], []),
        "mfa": connexion.mfa_active(user) if local else None})


def _api_authentik():
    from support import authentik
    return authentik.configure()


@equipe
@require_POST
def profil_photo(request):
    user = request.user
    action = request.POST.get("action")
    if action == "retirer":
        photos.retirer(user)
        messages.success(request, _("Photo retirée : vos initiales s'affichent à la place."))
    elif action == "fournisseur":
        if connexion.est_compte_local(user) or not settings.OIDC_ACTIVE:
            raise Http404
        if photos.suivre_fournisseur(user):
            messages.success(request, _("Photo reprise de %(fournisseur)s.") % {"fournisseur": fournisseur()})
        else:
            messages.info(request, _("Votre photo suivra celle de %(fournisseur)s : elle sera reprise à votre "
                                     "prochaine connexion.") % {"fournisseur": fournisseur()})
    else:
        form = FormulairePhoto(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, _("Choisissez une image."))
            return redirect("profil")
        fichier = form.cleaned_data["photo"]
        if fichier.size > photos.POIDS_MAX:
            messages.error(request, _("Image trop lourde : 5 Mo au plus."))
            return redirect("profil")
        try:
            photos.enregistrer_perso(user, fichier.read())
        except photos.PhotoRefusee:
            messages.error(request, _("Image illisible. Envoyez une photo PNG, JPEG, WebP ou GIF."))
            return redirect("profil")
        messages.success(request, _("Photo enregistrée."))
    return redirect("profil")


@equipe
def photo(request, pk):
    """La photo d'un compte de l'équipe (réservée aux comptes connectés de l'équipe)."""
    from .models import Profil
    p = Profil.objects.filter(utilisateur_id=pk, utilisateur__in=get_user_model().objects.filter(is_staff=True)) \
        .only("photo", "photo_type", "photo_le").first()
    if not p or not p.photo:
        raise Http404
    etiquette = f'"{int(p.photo_le.timestamp())}"' if p.photo_le else '"0"'
    if request.headers.get("If-None-Match") == etiquette:
        return HttpResponseNotModified()
    reponse = HttpResponse(bytes(p.photo), content_type=p.photo_type or "image/webp")
    reponse["ETag"] = etiquette
    # L'adresse porte ?v=<horodatage> : une nouvelle photo change l'adresse.
    reponse["Cache-Control"] = "private, max-age=31536000, immutable" if request.GET.get("v") else "private, no-cache"
    reponse["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; sandbox"
    return reponse
