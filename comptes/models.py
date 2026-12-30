"""Comptes locaux : double authentification (TOTP) et journal des connexions.

Avec un fournisseur d'identité (OIDC), le fournisseur gère ces deux sujets ; ces tables servent aux
comptes locaux du PSA (installation sans fournisseur, ou compte de secours).
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class DoubleAuthentification(models.Model):
    """Double authentification d'un compte local : état, codes de secours.

    Les méthodes elles-mêmes sont à part, et un compte peut en avoir plusieurs : applications
    d'authentification (AppAuthentification, TOTP) et clés d'accès (CleAcces, WebAuthn/passkeys).
    La ligne existe et est active tant que le compte a au moins une méthode (comptes.methodes).
    """
    utilisateur = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                       related_name="double_authentification")
    active = models.BooleanField(_("active"), default=False)
    activee_le = models.DateTimeField(_("activée le"), null=True, blank=True)
    # Empreintes des codes de secours restants (à usage unique).
    codes_secours = models.JSONField(_("codes de secours"), default=list, blank=True)

    class Meta:
        verbose_name = _("double authentification")
        verbose_name_plural = _("doubles authentifications")

    def __str__(self):
        return f"{self.utilisateur} ({_('active') if self.active else _('en attente')})"


class AppAuthentification(models.Model):
    """Application d'authentification (TOTP, RFC 6238) d'un compte local. Un compte peut en avoir
    plusieurs (téléphone, gestionnaire de mots de passe…)."""
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                    related_name="apps_authentification")
    nom = models.CharField(_("nom"), max_length=80)
    # Secret chiffré par une clé dérivée de DJANGO_SECRET_KEY (comptes.totp) : une copie de la base
    # seule ne permet pas de générer les codes.
    secret_chiffre = models.TextField(_("secret chiffré"))
    # Dernier pas de 30 s accepté : un code déjà servi ne repasse pas (rejeu).
    dernier_pas = models.BigIntegerField(_("dernier pas accepté"), default=0)
    creee_le = models.DateTimeField(_("ajoutée le"), auto_now_add=True)
    utilisee_le = models.DateTimeField(_("utilisée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("application d'authentification")
        verbose_name_plural = _("applications d'authentification")
        ordering = ["creee_le"]

    def __str__(self):
        return self.nom


class CleAcces(models.Model):
    """Clé d'accès (passkey, clé de sécurité FIDO2/WebAuthn) d'un compte local, en second facteur."""
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cles_acces")
    nom = models.CharField(_("nom"), max_length=80)
    identifiant = models.CharField(_("identifiant de la clé"), max_length=1400, unique=True)  # base64url
    cle_publique = models.BinaryField(_("clé publique"))
    compteur = models.BigIntegerField(_("compteur de signatures"), default=0)
    transports = models.JSONField(_("transports"), default=list, blank=True)
    creee_le = models.DateTimeField(_("ajoutée le"), auto_now_add=True)
    utilisee_le = models.DateTimeField(_("utilisée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("clé d'accès")
        verbose_name_plural = _("clés d'accès")
        ordering = ["creee_le"]

    def __str__(self):
        return self.nom


class EvenementConnexion(models.Model):
    """Journal des connexions locales : sert aussi à limiter les essais (toutes les instances du
    serveur le partagent, contrairement à un cache en mémoire)."""

    class Type(models.TextChoices):
        MOT_DE_PASSE = "mot_de_passe", _("mot de passe")
        LIEN_DEMANDE = "lien_demande", _("lien de connexion demandé")
        LIEN_UTILISE = "lien_utilise", _("lien de connexion utilisé")
        OUBLI_DEMANDE = "oubli_demande", _("mot de passe oublié")
        MOT_DE_PASSE_CHANGE = "mot_de_passe_change", _("mot de passe changé")
        CODE = "code", _("code de double authentification")
        CLE = "cle", _("clé d'accès")
        MFA_ACTIVEE = "mfa_activee", _("double authentification activée")
        MFA_DESACTIVEE = "mfa_desactivee", _("double authentification désactivée")

    date = models.DateTimeField(_("date"), auto_now_add=True, db_index=True)
    type = models.CharField(_("type"), max_length=30, choices=Type.choices)
    reussi = models.BooleanField(_("réussi"), default=False)
    identifiant = models.CharField(_("identifiant saisi"), max_length=150, blank=True, db_index=True)
    ip = models.GenericIPAddressField(_("adresse IP"), null=True, blank=True, db_index=True)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        verbose_name = _("événement de connexion")
        verbose_name_plural = _("journal des connexions")
        ordering = ["-date"]

    def __str__(self):
        return f"{self.date:%d/%m/%Y %H:%M} {self.get_type_display()} {self.identifiant}"


class Profil(models.Model):
    """Photo de profil et préférences d'écran d'un compte de l'équipe.

    La photo est rangée dans la base (petite image carrée, réencodée) : pas de volume de fichiers à
    prévoir, et elle n'est servie qu'aux comptes connectés de l'équipe (comptes.views.photo).
    Avec un fournisseur d'identité, la photo peut suivre la sienne (claim « picture » à la connexion,
    ou API d'Authentik à la synchronisation) tant que la personne n'en a pas choisi une elle-même.
    """

    class Source(models.TextChoices):
        AUCUNE = "", _("aucune")
        PERSO = "perso", _("choisie par la personne")
        IDP = "idp", _("fournisseur d'identité")

    class TriClients(models.TextChoices):
        NOM = "nom", _("Tri : nom")
        CODE = "code", _("Tri : code client")

    class VuePipeline(models.TextChoices):
        COLONNES = "colonnes", _("Colonnes")
        TABLEAU = "tableau", _("Tableau")
        PREVISION = "prevision", _("Prévision")
        PRIORITES = "priorites", _("Priorités")

    utilisateur = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profil")
    tri_clients = models.CharField(_("tri de la liste des clients"), max_length=10,
                                   choices=TriClients.choices, default=TriClients.NOM)
    vue_pipeline = models.CharField(_("vue du pipeline"), max_length=10,
                                    choices=VuePipeline.choices, default=VuePipeline.COLONNES)
    photo = models.BinaryField(_("photo"), null=True, blank=True, editable=False)
    photo_type = models.CharField(_("type de la photo"), max_length=30, blank=True)
    photo_source = models.CharField(_("origine de la photo"), max_length=10, choices=Source.choices, blank=True)
    photo_le = models.DateTimeField(_("photo changée le"), null=True, blank=True)
    # Adresse (ou empreinte d'une image en ligne « data: ») de la dernière photo lue chez le fournisseur :
    # tant qu'elle ne change pas, la photo n'est pas retéléchargée à chaque connexion.
    photo_idp_origine = models.CharField(_("origine chez le fournisseur"), max_length=500, blank=True)
    suivre_idp = models.BooleanField(_("reprendre la photo du fournisseur d'identité"), default=True)

    class Meta:
        verbose_name = _("profil")
        verbose_name_plural = _("profils")

    def __str__(self):
        return str(self.utilisateur)


class Disposition(models.Model):
    """Ordre des blocs d'un écran, choisi par une personne pour elle seule (onglets de la fiche client :
    la même disposition vaut pour tous les clients). Sans ligne : la disposition d'origine."""
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dispositions")
    ecran = models.CharField(_("écran"), max_length=40)
    colonnes = models.JSONField(_("colonnes"), default=list)  # [[clés de la colonne 1], [clés de la colonne 2]]

    class Meta:
        verbose_name = _("disposition d'écran")
        verbose_name_plural = _("dispositions d'écran")
        constraints = [models.UniqueConstraint(fields=["utilisateur", "ecran"], name="disposition_unique_par_ecran")]

    def __str__(self):
        return f"{self.utilisateur} · {self.ecran}"
