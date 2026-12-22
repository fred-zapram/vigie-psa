"""Appareils Apple gérés dans Mosyle, rattachés aux clients du PSA.

Deux façons de relier un client à Mosyle (réglage « Lien Mosyle » de la fiche client) :
- compte Mosyle de la société, partagé : les appareils du client portent une étiquette (tag) Mosyle,
  par défaut son code client (CUAAMM-XXXX) ;
- compte Mosyle dédié au client : ses identifiants d'API sont lus dans son coffre 1Password
  (« <code> - <nom> », élément « API - Mosyle - <nom> »), jamais enregistrés par le PSA. Voir cles.py.
"""
from django.db import models
from django.utils import timezone

from clients.models import Client
from django.utils.translation import gettext_lazy as _


class LienMosyle(models.Model):
    class Mode(models.TextChoices):
        ETIQUETTE = "etiquette", _("Compte Mosyle de la société, appareils étiquetés")
        DEDIE = "dedie", _("Compte Mosyle dédié au client (identifiants dans 1Password)")

    client = models.OneToOneField(Client, on_delete=models.CASCADE, related_name="lien_mosyle")
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.ETIQUETTE)
    etiquette = models.CharField(
        _("étiquette Mosyle"), max_length=100, blank=True,
        help_text=_("Tag porté par les appareils du client dans Mosyle. Vide : le code client."))
    element_1password = models.CharField(
        _("élément 1Password"), max_length=100, default="", blank=True,
        help_text=_("Compte dédié : titre de l'élément dans le coffre du client. Vide : « API - Mosyle - Nom du client »."))
    derniere_synchro = models.DateTimeField(_("dernière synchronisation"), null=True, blank=True)
    dernier_resultat = models.CharField(_("dernier résultat"), max_length=300, blank=True)
    en_erreur = models.BooleanField(default=False)

    class Meta:
        verbose_name = _("lien Mosyle")
        verbose_name_plural = _("liens Mosyle")

    def __str__(self):
        return (_("Mosyle · %(client)s") % {"client": self.client})

    @property
    def etiquette_effective(self):
        return (self.etiquette or self.client.code_client or "").strip()


class CleMosyle(models.Model):
    """Ce que le PSA sait de la clé d'API Mosyle d'un client : où elle est et si elle marche.

    Jamais les valeurs, ni même une empreinte : elles sont relues dans 1Password à chaque usage."""
    class Etat(models.TextChoices):
        SANS_COFFRE = "sans_coffre", _("Coffre introuvable")
        ABSENTE = "absente", _("Pas de clé")
        INCOMPLETE = "incomplete", _("Incomplète")
        ILLISIBLE = "illisible", _("Illisible")
        PRETE = "prete", _("Prête")

    class Test(models.TextChoices):
        JAMAIS = "", _("Jamais testée")
        OK = "ok", _("Acceptée")
        REFUS = "erreur", _("En échec")

    client = models.OneToOneField(Client, on_delete=models.CASCADE, related_name="cle_mosyle")
    etat = models.CharField(_("état"), max_length=12, choices=Etat.choices)
    coffre = models.CharField(_("coffre 1Password"), max_length=200, blank=True)
    element = models.CharField(_("élément 1Password"), max_length=200, blank=True)
    manquants = models.JSONField(_("champs manquants"), default=list, blank=True)
    precision = models.CharField(_("précision"), max_length=300, blank=True)
    lue_le = models.DateTimeField(_("lue dans 1Password le"))
    test = models.CharField(_("test de connexion"), max_length=10, choices=Test.choices, default="", blank=True)
    test_message = models.CharField(_("résultat du test"), max_length=500, blank=True)
    teste_le = models.DateTimeField(_("testée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("clé Mosyle")
        verbose_name_plural = _("clés Mosyle")

    def __str__(self):
        return _("Clé Mosyle · %(client)s") % {"client": self.client}

    @property
    def libelles_manquants(self):
        from .api import LIBELLES
        return ", ".join(str(LIBELLES.get(c, c)) for c in self.manquants)


class AppareilMosyle(models.Model):
    """Copie en lecture seule d'un appareil Mosyle, remplacée à chaque synchronisation."""
    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="appareils_mosyle")
    udid = models.CharField("UDID", max_length=100)
    numero_serie = models.CharField(_("numéro de série"), max_length=50, blank=True)
    nom = models.CharField(max_length=200, blank=True)
    modele = models.CharField(_("modèle"), max_length=200, blank=True)
    systeme = models.CharField(_("système"), max_length=20, blank=True)
    version_systeme = models.CharField("version", max_length=30, blank=True)
    utilisateur = models.CharField(max_length=200, blank=True)
    utilisateur_email = models.EmailField(blank=True)
    numero_inventaire = models.CharField(_("numéro d'inventaire"), max_length=100, blank=True)
    etiquettes = models.CharField(max_length=500, blank=True)
    supervise = models.BooleanField(_("supervisé"), default=False)
    inscription = models.CharField(max_length=50, blank=True)
    disque_libre_go = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    disque_total_go = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    batterie = models.PositiveSmallIntegerField(null=True, blank=True)
    dernier_contact = models.DateTimeField(_("dernier contact"), null=True, blank=True)
    vu_le = models.DateTimeField(_("vu par la synchronisation"), default=timezone.now)

    class Meta:
        ordering = ["nom", "numero_serie"]
        constraints = [models.UniqueConstraint(fields=["client", "udid"], name="appareil_mosyle_unique")]
        verbose_name = _("appareil Mosyle")
        verbose_name_plural = _("appareils Mosyle")

    def __str__(self):
        return self.nom or self.numero_serie or self.udid

    @property
    def silencieux(self):
        """Pas de contact depuis plus de 30 jours (appareil éteint, perdu ou désinscrit)."""
        return bool(self.dernier_contact and (timezone.now() - self.dernier_contact).days > 30)

    @property
    def libelle_systeme(self):
        return {"mac": "macOS", "ios": "iOS", "ipados": "iPadOS", "tvos": "tvOS",
                "visionos": "visionOS"}.get(self.systeme.lower(), self.systeme)
