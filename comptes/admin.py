from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from . import connexion
from .models import DoubleAuthentification, EvenementConnexion


@admin.register(EvenementConnexion)
class EvenementConnexionAdmin(admin.ModelAdmin):
    list_display = ("date", "type", "reussi", "identifiant", "ip", "utilisateur")
    list_filter = ("type", "reussi")
    search_fields = ("identifiant", "ip")
    date_hierarchy = "date"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(DoubleAuthentification)
class DoubleAuthentificationAdmin(admin.ModelAdmin):
    """Téléphone perdu sans code de secours : supprimer la ligne ; le compte en reconfigure une."""
    list_display = ("utilisateur", "active", "activee_le")
    fields = ("utilisateur", "active", "activee_le")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False


@admin.action(description=gettext_lazy("Envoyer un lien pour choisir le mot de passe"))
def envoyer_lien_mot_de_passe(modeladmin, request, queryset):
    """Invitation d'un nouveau compte local (créé sans mot de passe) ou mot de passe à refaire."""
    envoyes, ignores = 0, 0
    for user in queryset:
        if not (connexion.est_compte_local(user) and user.email):
            ignores += 1
            continue
        lien = request.build_absolute_uri(reverse("mot_de_passe_nouveau", kwargs={
            "uidb64": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user)}))
        connexion.envoyer_mail(request, user, _("Choisissez votre mot de passe"), "mot_de_passe_oublie", {
            "lien": lien, "minutes": settings.PASSWORD_RESET_TIMEOUT // 60, "invitation": True})
        envoyes += 1
    if envoyes:
        modeladmin.message_user(request, _("Lien envoyé à %(n)s compte(s).") % {"n": envoyes}, messages.SUCCESS)
    if ignores:
        modeladmin.message_user(request, _("%(n)s compte(s) ignoré(s) : sans adresse mail, inactif, hors de "
                                           "l'équipe ou géré par le fournisseur d'identité.") % {"n": ignores},
                                messages.WARNING)


User = get_user_model()
if admin.site.is_registered(User):
    admin.site.unregister(User)


@admin.register(User)
class CompteAdmin(UserAdmin):
    actions = [envoyer_lien_mot_de_passe]
