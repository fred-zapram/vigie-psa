"""Devis, factures et relances envoyés au client par e-mail, et boîtes d'où ils partent.

Chaque essai laisse une trace, réussi ou non : destinataires, objet, texte, pièces jointes. Le PDF lui-même
n'est pas gardé (le devis se régénère, la facture est chez Pennylane).
"""
import uuid

from django.conf import settings
from django.db import models

from clients.models import Client
from integrations.chiffrement import chiffrer, dechiffrer
from django.utils.translation import gettext_lazy as _


class BoiteEnvoi(models.Model):
    """Boîte mail d'où l'équipe écrit aux clients (envois.boites dit qui peut se servir de laquelle).

    - Personnelle (`proprietaire`) : ajoutée par la personne dans son profil, elle seule s'en sert.
    - Partagée (sans propriétaire) : réglée par un administrateur, ouverte aux `personnes` choisies.
    Le mot de passe est chiffré et jamais réaffiché. Une boîte partagée sans mot de passe est une autre
    adresse du compte du serveur (alias) : elle s'envoie avec ce compte.
    """
    class Signature(models.TextChoices):
        AUTO = "auto", _("Automatique (nom, société, adresse)")
        EDITEUR = "editeur", _("Composée dans l'éditeur")
        HTML = "html", _("Code HTML collé")

    cle = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # lie le chiffré à cette ligne
    adresse = models.EmailField(_("adresse"))
    nom = models.CharField(_("nom affiché"), max_length=120, blank=True)
    identifiant = models.CharField(_("compte de connexion"), max_length=250, blank=True)
    mot_de_passe_chiffre = models.TextField(_("mot de passe chiffré"), blank=True, editable=False)
    proprietaire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                                     related_name="boites_envoi", verbose_name=_("propriétaire"))
    personnes = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="boites_envoi_partagees",
                                       verbose_name=_("personnes autorisées"))
    signature_format = models.CharField(_("type de signature"), max_length=7, choices=Signature.choices, default=Signature.AUTO)
    signature_editeur = models.TextField(_("signature composée"), blank=True)
    signature_html = models.TextField(_("code HTML de la signature"), blank=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["adresse"]
        verbose_name = _("boîte d'envoi")
        verbose_name_plural = _("boîtes d'envoi")
        constraints = [
            models.UniqueConstraint(fields=["adresse"], condition=models.Q(proprietaire__isnull=True),
                                    name="boite_envoi_partagee_unique"),
            models.UniqueConstraint(fields=["adresse", "proprietaire"], name="boite_envoi_personnelle_unique"),
        ]

    def __str__(self):
        return self.adresse

    @property
    def signature(self):
        """Contenu de la signature choisie ; vide si elle est automatique."""
        return {self.Signature.EDITEUR: self.signature_editeur, self.Signature.HTML: self.signature_html}.get(
            self.signature_format, "")

    @property
    def contexte(self):
        return f"envois/boite/{self.cle}"

    @property
    def mot_de_passe(self):
        return dechiffrer(self.mot_de_passe_chiffre, self.contexte) if self.mot_de_passe_chiffre else ""

    @mot_de_passe.setter
    def mot_de_passe(self, valeur):
        self.mot_de_passe_chiffre = chiffrer(valeur, self.contexte) if valeur else ""


class Envoi(models.Model):
    class Genre(models.TextChoices):
        DEVIS = "devis", _("Devis")
        FACTURE = "facture", _("Facture")
        RELANCE = "relance", _("Relance")

    class Statut(models.TextChoices):
        ENVOYE = "envoye", _("Envoyé")
        ECHEC = "echec", _("Échec")

    genre = models.CharField(max_length=8, choices=Genre.choices)
    # Vide pour la relance d'une piste qui n'a pas encore de fiche client.
    client = models.ForeignKey(Client, on_delete=models.CASCADE, null=True, blank=True, related_name="envois")
    activite = models.ForeignKey("commercial.Activite", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="envois", verbose_name=_("relance"))
    proposition = models.ForeignKey("commercial.Proposition", on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="envois", verbose_name="devis")
    facture = models.ForeignKey("facturation.Facture", on_delete=models.CASCADE, null=True, blank=True,
                                related_name="envois")
    expediteur = models.CharField("de", max_length=250)
    destinataires = models.TextField(_("à"), help_text=_("Adresses séparées par des virgules."))
    copie = models.TextField("copie", blank=True)
    objet = models.CharField(max_length=250)
    corps = models.TextField("message")
    pieces = models.JSONField(_("pièces jointes"), default=list, blank=True,
                              help_text="[{nom, octets}] : noms et tailles seulement.")
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.ENVOYE)
    erreur = models.TextField(blank=True)
    message_id = models.CharField(max_length=250, blank=True)
    copie_envoyes = models.BooleanField(_("rangé dans « Envoyés »"), default=False)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                            related_name="+")
    cree_le = models.DateTimeField("le", auto_now_add=True)

    class Meta:
        ordering = ["-cree_le", "-pk"]
        verbose_name = _("envoi par e-mail")
        verbose_name_plural = _("envois par e-mail")

    def __str__(self):
        return f"{self.objet} → {self.destinataires}"

    @property
    def reussi(self):
        return self.statut == self.Statut.ENVOYE


class DepotDocument(models.Model):
    """Devis, bon de commande ou facture rangé dans le dossier de son client (voir envois/depot.py).

    Sans chemin, le document n'est pas déposé : dernier essai raté, ou document antérieur à cette fonction."""

    class Genre(models.TextChoices):
        DEVIS = "devis", _("Devis")
        BON = "bon", _("Bon de commande")
        FACTURE = "facture", _("Facture")

    genre = models.CharField(max_length=8, choices=Genre.choices)
    # Clé du devis ou du bon ; identifiant Pennylane de la facture, stable d'une synchro à l'autre.
    objet_id = models.PositiveBigIntegerField()
    chemin = models.CharField(max_length=500, blank=True)
    empreinte = models.CharField(max_length=64, blank=True)
    anterieur = models.BooleanField(default=False)
    essaye_le = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["genre", "objet_id"], name="depot_document_unique")]
        verbose_name = _("document déposé")
        verbose_name_plural = _("documents déposés")

    def __str__(self):
        return self.chemin or f"{self.get_genre_display()} {self.objet_id}"
