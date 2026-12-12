"""Réglages > Utilisateurs : inviter, désactiver, réactiver les comptes de l'équipe et régler leurs groupes.

Deux sortes de comptes :
- comptes locaux (sans fournisseur d'identité) : tout se règle ici (nom, adresse, administrateur,
  groupes qui ouvrent les modules, double authentification) ;
- comptes du fournisseur d'identité (« ak-… ») : nom, groupes et rôle viennent du fournisseur à
  chaque connexion. Ici, on peut seulement couper leur accès au PSA (désactiver) ou le rendre.

Garde-fous : on ne se désactive pas soi-même, on ne retire pas ses propres droits d'administrateur,
et il reste toujours au moins un administrateur actif.
"""
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from comptes import connexion, invitations
from comptes.models import DoubleAuthentification

from .models import GroupeAuthentik
from .modules import disponibles, modules_de
from .views import _technique, administrateur

User = get_user_model()


def equipe():
    return User.objects.filter(is_staff=True)


def etat(u):
    if not u.is_active:
        return "desactive"
    if invitations.en_attente(u):
        return "invite"
    return "actif"


def groupes_choisissables():
    """Groupes qui ouvrent des modules (ceux d'un fournisseur, s'il y en a un, n'apparaissent pas ici
    pour un compte local : ils seraient vidés à la prochaine synchronisation)."""
    return [g for g in GroupeAuthentik.objects.prefetch_related("modules") if not _technique(g.nom)]


def autres_admins(u):
    return equipe().filter(is_active=True, is_superuser=True).exclude(pk=u.pk).exists()


class FormulaireCompte(forms.Form):
    first_name = forms.CharField(label=gettext_lazy("Prénom"), max_length=150)
    last_name = forms.CharField(label=gettext_lazy("Nom"), max_length=150, required=False)
    email = forms.EmailField(label=gettext_lazy("Adresse mail"))
    administrateur = forms.BooleanField(label=gettext_lazy("Administrateur"), required=False,
                                        help_text=gettext_lazy("Tous les modules et les Réglages."))
    groupes = forms.MultipleChoiceField(label=gettext_lazy("Groupes"), required=False,
                                        widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, compte=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.compte = compte
        self.fields["groupes"].choices = [(str(g.pk), g.nom) for g in groupes_choisissables()]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        autres = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email))
        if self.compte is not None:
            autres = autres.exclude(pk=self.compte.pk)
        if autres.exclude(username__startswith="ak-").exists():
            raise forms.ValidationError(_("Un compte utilise déjà cette adresse."))
        return email


def _ligne(u):
    return {"user": u, "etat": etat(u), "local": not u.username.startswith("ak-"),
            "groupes": [g for g in u.groupes_authentik.all() if not _technique(g.nom)],
            "mfa": getattr(getattr(u, "double_authentification", None), "active", False)}


@administrateur
def liste(request):
    filtre = request.GET.get("etat", "")
    comptes = [_ligne(u) for u in equipe().prefetch_related("groupes_authentik")
               .select_related("double_authentification").order_by("-is_active", "first_name", "last_name", "username")]
    compte = {e: sum(1 for c in comptes if c["etat"] == e) for e in ("actif", "invite", "desactive")}
    if filtre in compte:
        comptes = [c for c in comptes if c["etat"] == filtre]
    return render(request, "droits/utilisateurs.html", {
        "comptes": comptes, "filtre": filtre, "compte": compte, "total": sum(compte.values()),
        "oidc": settings.OIDC_ACTIVE, "fournisseur": _fournisseur(),
        "groupe_utilisateurs": settings.PSA_GROUPE_UTILISATEURS, "groupe_admins": settings.PSA_GROUPE_ADMINS})


def _fournisseur():
    from comptes.profil import fournisseur
    return fournisseur()


def _appliquer(u, donnees):
    u.first_name = donnees["first_name"].strip()
    u.last_name = donnees["last_name"].strip()
    u.email = donnees["email"]
    u.is_superuser = donnees["administrateur"]
    u.save()
    if not u.is_superuser:
        u.groups.add(Group.objects.get_or_create(name="Équipe CRM")[0])
    valides = {str(g.pk) for g in groupes_choisissables()}
    u.groupes_authentik.set([pk for pk in donnees["groupes"] if pk in valides])


@administrateur
def inviter(request):
    form = FormulaireCompte(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            u = User(username=form.cleaned_data["email"], is_staff=True, is_active=True)
            u.set_unusable_password()
            _appliquer(u, form.cleaned_data)
        try:
            invitations.envoyer(request, u)
            messages.success(request, _("Invitation envoyée à %(email)s.") % {"email": u.email})
        except OSError:
            if settings.PSA_MAIL_REGLE:
                messages.warning(request, _("Compte créé, mais le mail n'est pas parti : vérifiez le serveur d'envoi, "
                                            "puis « Renvoyer l'invitation », ou copiez le lien d'invitation ci-dessous."))
            else:
                messages.success(request, _("Compte créé. Aucun serveur d'envoi n'est réglé : copiez le lien "
                                            "d'invitation ci-dessous et transmettez-le à %(prenom)s.")
                                 % {"prenom": u.first_name or u.email})
        return redirect("utilisateur", pk=u.pk)
    return render(request, "droits/utilisateur.html", {
        "form": form, "nouveau": True, "groupes": groupes_choisissables(),
        "choisis": set(form["groupes"].value() or []), "oidc": settings.OIDC_ACTIVE, "fournisseur": _fournisseur(),
        "jours": settings.PSA_INVITATION_JOURS})


@administrateur
def fiche(request, pk):
    u = get_object_or_404(equipe(), pk=pk)
    local = not u.username.startswith("ak-")
    form = None
    if local:
        initial = {"first_name": u.first_name, "last_name": u.last_name, "email": u.email,
                   "administrateur": u.is_superuser,
                   "groupes": [str(g.pk) for g in u.groupes_authentik.all()]}
        form = FormulaireCompte(request.POST or None, initial=initial, compte=u)
        if request.method == "POST" and form.is_valid():
            if u == request.user and not form.cleaned_data["administrateur"]:
                messages.error(request, _("Vous ne pouvez pas retirer vos propres droits d'administrateur."))
            elif u.is_superuser and not form.cleaned_data["administrateur"] and not autres_admins(u):
                messages.error(request, _("Il faut garder au moins un administrateur actif."))
            else:
                _appliquer(u, form.cleaned_data)
                messages.success(request, _("Compte enregistré. Les droits s'appliquent dès la prochaine page ouverte."))
                return redirect("utilisateur", pk=u.pk)
    ouverts = modules_de(u) if u.is_active else frozenset()
    presents = disponibles()
    return render(request, "droits/utilisateur.html", {
        "cible": u, "local": local, "form": form, "etat": etat(u), "groupes": groupes_choisissables(),
        "choisis": set(form["groupes"].value() or []) if form else set(),
        "groupes_idp": [g for g in u.groupes_authentik.all() if not _technique(g.nom)],
        "modules_ouverts": [d.nom for d in presents if d.code in ouverts],
        "mfa": DoubleAuthentification.objects.filter(utilisateur=u, active=True).first(),
        "moi": u == request.user, "oidc": settings.OIDC_ACTIVE, "fournisseur": _fournisseur(),
        "jours": settings.PSA_INVITATION_JOURS, "mail_regle": settings.PSA_MAIL_REGLE,
        "lien_invitation": invitations.lien(request, u) if local and invitations.en_attente(u) else ""})


@administrateur
@require_POST
def action(request, pk):
    u = get_object_or_404(equipe(), pk=pk)
    quoi = request.POST.get("action")
    local = not u.username.startswith("ak-")
    if quoi == "desactiver":
        if u == request.user:
            messages.error(request, _("Vous ne pouvez pas désactiver votre propre compte."))
        elif u.is_superuser and not autres_admins(u):
            messages.error(request, _("Il faut garder au moins un administrateur actif."))
        else:
            u.is_active = False
            u.save(update_fields=["is_active"])
            # Ses sessions ouvertes tombent à la page suivante (les deux méthodes de connexion
            # refusent un compte désactivé) ; ses liens de connexion par mail ne valent plus rien.
            messages.success(request, _("%(nom)s n'a plus accès à Vigie PSA.") % {"nom": u.get_full_name() or u.username})
    elif quoi == "reactiver":
        u.is_active = True
        u.save(update_fields=["is_active"])
        messages.success(request, _("%(nom)s a de nouveau accès à Vigie PSA.") % {"nom": u.get_full_name() or u.username})
    elif quoi == "inviter" and local and u.is_active and u.email:
        try:
            if invitations.en_attente(u):
                invitations.envoyer(request, u)
                messages.success(request, _("Invitation renvoyée à %(email)s.") % {"email": u.email})
            else:
                _lien_mot_de_passe(request, u)
                messages.success(request, _("Lien pour choisir un nouveau mot de passe envoyé à %(email)s.")
                                 % {"email": u.email})
        except OSError:
            messages.error(request, _("Le mail n'est pas parti : vérifiez le serveur d'envoi (EMAIL_HOST)."))
    elif quoi == "mfa" and local:
        from comptes.methodes import tout_retirer
        tout_retirer(u)
        if settings.PSA_MFA_OBLIGATOIRE:
            messages.success(request, _("Double authentification réinitialisée : elle sera reconfigurée à la "
                                        "prochaine connexion."))
        else:
            messages.success(request, _("Double authentification réinitialisée."))
    return redirect(request.POST.get("retour") == "liste" and reverse("utilisateurs") or reverse("utilisateur", args=[u.pk]))


def _lien_mot_de_passe(request, u):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode
    lien = request.build_absolute_uri(reverse("mot_de_passe_nouveau", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(u.pk)), "token": default_token_generator.make_token(u)}))
    connexion.envoyer_mail(request, u, _("Choisissez votre mot de passe"), "mot_de_passe_oublie", {
        "lien": lien, "minutes": settings.PASSWORD_RESET_TIMEOUT // 60, "invitation": False})

