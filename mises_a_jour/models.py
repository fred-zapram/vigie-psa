"""Réglages › Mises à jour : versions publiées, webhook de redéploiement, déploiements programmés."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from integrations.chiffrement import chiffrer, dechiffrer


class Reglage(models.Model):
    """Une seule ligne (pk=1) : source du journal, webhook de redéploiement, dernière vérification.

    L'adresse du webhook et son jeton sont rangés chiffrés (une adresse de webhook contient souvent
    elle-même une clé) ; l'écran n'en montre que le nom d'hôte."""
    METHODES = [("POST", "POST"), ("GET", "GET")]

    source = models.URLField(_("journal des versions publiées"), max_length=500, blank=True)
    webhook_chiffre = models.TextField(blank=True)
    methode = models.CharField(_("méthode"), max_length=4, choices=METHODES, default="POST")
    entete = models.CharField(_("en-tête du jeton"), max_length=60, default="Authorization")
    jeton_chiffre = models.TextField(blank=True)
    verifie_le = models.DateTimeField(null=True, blank=True)
    erreur = models.TextField(blank=True)
    nouveautes = models.JSONField(default=list, blank=True)  # [{"version", "date", "texte"}], la plus récente d'abord
    modifie_le = models.DateTimeField(auto_now=True)
    modifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        verbose_name = _("réglage des mises à jour")
        verbose_name_plural = _("réglages des mises à jour")

    def __str__(self):
        return str(_("Mises à jour"))

    @classmethod
    def obtenir(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def webhook(self):
        return dechiffrer(self.webhook_chiffre) if self.webhook_chiffre else ""

    @webhook.setter
    def webhook(self, valeur):
        self.webhook_chiffre = chiffrer(valeur) if valeur else ""

    @property
    def jeton(self):
        return dechiffrer(self.jeton_chiffre) if self.jeton_chiffre else ""

    @jeton.setter
    def jeton(self, valeur):
        self.jeton_chiffre = chiffrer(valeur) if valeur else ""

    @property
    def webhook_hote(self):
        from urllib.parse import urlsplit
        return urlsplit(self.webhook).hostname or ""

    @property
    def derniere(self):
        """La plus récente des versions publiées plus récentes que celle installée, ou None."""
        return self.nouveautes[0] if self.nouveautes else None


class Deploiement(models.Model):
    """Un appel du webhook de redéploiement, programmé ou immédiat."""
    class Statut(models.TextChoices):
        PROGRAMME = "programme", _("Programmé")
        EN_COURS = "en_cours", _("Lancement…")
        LANCE = "lance", _("Lancé, en attente de la nouvelle version")
        INSTALLE = "installe", _("Installé")
        A_VERIFIER = "a_verifier", _("À vérifier")
        ECHEC = "echec", _("Échec")
        ANNULE = "annule", _("Annulé")

    ACTIFS = (Statut.PROGRAMME, Statut.EN_COURS, Statut.LANCE)

    version_cible = models.CharField(_("version visée"), max_length=20)
    version_depart = models.CharField(_("version de départ"), max_length=20)
    prevu_le = models.DateTimeField(_("prévu le"))
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.PROGRAMME)
    par = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                            related_name="+")
    cree_le = models.DateTimeField(auto_now_add=True)
    lance_le = models.DateTimeField(null=True, blank=True)
    termine_le = models.DateTimeField(null=True, blank=True)
    code_http = models.PositiveSmallIntegerField(null=True, blank=True)
    message = models.TextField(blank=True)

    class Meta:
        ordering = ["-prevu_le", "-pk"]
        verbose_name = _("déploiement")
        verbose_name_plural = _("déploiements")

    def __str__(self):
        return f"{self.version_depart} → {self.version_cible} ({self.prevu_le:%d/%m/%Y %H:%M})"
