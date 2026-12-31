"""Documents de projet : études, propositions, audits, dossiers de réalisation.

Un document appartient à un client ; il peut suivre un devis (dont il reprend les coûts) et un projet.
Son plan se modifie avec l'éditeur de la documentation permanente (documentation/structure.py), sans le
niveau « partie », qui reste vide ici. Aucun secret n'y est cité : ces documents partent chez le client.
"""
from django.conf import settings
from django.db import models, transaction
from django.utils.translation import gettext_lazy as _

from clients.models import Client
from config.theme import societe_nom
from documentation.models import Documentation, LigneDePlan
from support.stockage import stockage_pieces_jointes

from . import rendu

CHAMPS_PLAN = ("cle", "partie", "chapitre", "titre", "ordre", "aide")
TLP = Documentation.TLP


class ModeleDocument(models.Model):
    """Chapitrage type proposé à la création d'un document."""
    nom = models.CharField(_("nom"), max_length=80, unique=True)
    pour_qui = models.CharField(_("quand s'en servir"), max_length=150, blank=True)
    tlp = models.CharField(_("diffusion (TLP)"), max_length=12, choices=TLP.choices, default=TLP.AMBER)
    actif = models.BooleanField(_("proposé"), default=True)
    ordre = models.PositiveIntegerField(_("ordre"), default=100)
    modifie_le = models.DateTimeField(_("modifié le"), auto_now=True)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = _("modèle de document")
        verbose_name_plural = _("modèles de document")

    def __str__(self):
        return self.nom

    @classmethod
    @transaction.atomic
    def nouveau(cls, nom, source=None):
        """Un modèle vide, ou copié d'un modèle ou d'un document : plan et textes d'exemple, jamais le
        texte rédigé pour un client."""
        modele = cls.objects.create(nom=nom)
        if source is not None:
            modele.tlp = source.tlp
            modele.pour_qui = getattr(source, "pour_qui", "")
            modele.save()
            SectionModeleDocument.objects.bulk_create([
                SectionModeleDocument(modele=modele, contenu=s.trame, **{c: getattr(s, c) for c in CHAMPS_PLAN})
                for s in source.sections.all()])
        return modele


class SectionModeleDocument(LigneDePlan):
    modele = models.ForeignKey(ModeleDocument, on_delete=models.CASCADE, related_name="sections")

    class Meta:
        ordering = ["ordre", "id"]
        constraints = [models.UniqueConstraint(fields=["modele", "cle"], name="section_unique_par_modele_document")]
        verbose_name = _("section de modèle de document")
        verbose_name_plural = _("sections de modèle de document")

    @property
    def trame(self):
        return self.contenu


class DocumentProjet(models.Model):
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="documents_projet",
                               verbose_name=_("client"))
    titre = models.CharField(_("titre"), max_length=120,
                             help_text=_("Affiché sur la page de garde, ex. « Gestion moderne de parc »."))
    modele = models.ForeignKey(ModeleDocument, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="documents", verbose_name=_("chapitrage"))
    tlp = models.CharField(_("diffusion (TLP)"), max_length=12, choices=TLP.choices, default=TLP.AMBER)
    resume = models.TextField(_("résumé"), blank=True)
    devis = models.ForeignKey("commercial.Proposition", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="documents_projet", verbose_name=_("devis"))
    projet = models.ForeignKey("projets.Projet", on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="documents", verbose_name=_("projet"))
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="+", verbose_name=_("auteur"))
    cree_le = models.DateTimeField(_("créé le"), auto_now_add=True)
    modifie_le = models.DateTimeField(_("modifié le"), auto_now=True)

    class Meta:
        ordering = ["-modifie_le", "-id"]
        verbose_name = _("document de projet")
        verbose_name_plural = _("documents de projet")

    def __str__(self):
        return self.titre

    def appliquer_modele(self):
        """Sections de départ : le texte d'exemple est déjà en place, il n'y a plus qu'à le corriger."""
        def adapte(texte):
            return texte.replace("{client}", self.client.nom).replace("{societe}", societe_nom())
        SectionDocument.objects.bulk_create([
            SectionDocument(document=self, contenu=adapte(s.contenu), trame=s.contenu,
                            **{c: getattr(s, c) for c in CHAMPS_PLAN})
            for s in (self.modele.sections.all() if self.modele else ())])

    def textes(self):
        return [self.resume, *(s.contenu for s in self.sections.all())]

    @property
    def cite_couts(self):
        """Le document montre les montants du devis relié."""
        return bool(self.devis_id) and any(rendu.cite_couts(t) for t in self.textes())

    def manques(self):
        """[(section ou None pour le résumé, [ce qui manque])] : ce qui empêche une version finale."""
        images = {i.pk for i in self.images.all()}
        lignes = [(None, rendu.manques(self.resume, self.devis_id, images))]
        lignes += [(s, rendu.manques(s.contenu, self.devis_id, images)) for s in self.sections.all()]
        return [(s, m) for s, m in lignes if m]

    def avancement(self):
        etats = [s.etat for s in self.sections.all()]
        redigees, a_completer = etats.count("redigee"), etats.count("a_completer")
        return {"total": len(etats), "redigees": redigees, "a_completer": a_completer, "vides": etats.count("vide"),
                "pourcent": round((redigees + a_completer / 2) * 100 / (len(etats) or 1))}

    def dernier_export(self):
        return next(iter(self.exports.all()), None)


class SectionDocument(LigneDePlan):
    document = models.ForeignKey(DocumentProjet, on_delete=models.CASCADE, related_name="sections")
    trame = models.TextField(_("trame"), blank=True)
    modifie_le = models.DateTimeField(_("modifiée le"), auto_now=True)
    modifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", editable=False, verbose_name=_("modifiée par"))

    class Meta:
        ordering = ["ordre", "id"]
        constraints = [models.UniqueConstraint(fields=["document", "cle"], name="section_unique_par_document")]
        verbose_name = _("section de document")
        verbose_name_plural = _("sections de document")

    @property
    def etat(self):
        from documentation.rendu import etat
        return etat(self.contenu)


class SectionRetiree(LigneDePlan):
    """Corbeille : le texte d'une section retirée du plan."""
    document = models.ForeignKey(DocumentProjet, on_delete=models.CASCADE, related_name="corbeille")
    trame = models.TextField(_("trame"), blank=True)
    supprimee_le = models.DateTimeField(_("supprimée le"), auto_now_add=True)
    supprimee_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                      related_name="+", editable=False, verbose_name=_("supprimée par"))

    class Meta:
        ordering = ["-supprimee_le", "-id"]
        verbose_name = _("section retirée")
        verbose_name_plural = _("sections retirées")


class ImageDocument(models.Model):
    """Schéma ou capture, gardé en base (réencodé en PNG ou JPEG, les formats que lit XeLaTeX)."""
    document = models.ForeignKey(DocumentProjet, on_delete=models.CASCADE, related_name="images")
    nom = models.CharField(_("nom"), max_length=120)
    contenu = models.BinaryField()
    type_mime = models.CharField(_("type"), max_length=20)
    cree_le = models.DateTimeField(_("ajoutée le"), auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = _("image de document")
        verbose_name_plural = _("images de document")

    def __str__(self):
        return self.nom

    @property
    def marque(self):
        return "{{image:%d|%s}}" % (self.pk, self.nom)

    @property
    def fichier(self):
        """Nom du fichier dans le dossier de compilation."""
        return f"image-{self.pk}.{'jpg' if self.type_mime == 'image/jpeg' else 'png'}"


def chemin_export(instance, nom):
    """<dossier du client>/Projets/, ou le sous-dossier du devis, à côté de ses annexes."""
    from annexes.models import dossier_devis
    doc = instance.document
    if doc.devis_id:
        return f"{dossier_devis(doc.devis)}/{nom}"
    base = doc.client.dossier_nextcloud or f"{settings.NEXTCLOUD_RACINE_CLIENTS}/_A QUALIFIER"
    return f"{base.rstrip('/')}/Projets/{nom}"


class ExportDocument(models.Model):
    """Version finale déposée dans le dossier du client. Une version déposée n'est jamais remplacée."""
    document = models.ForeignKey(DocumentProjet, on_delete=models.CASCADE, related_name="exports")
    version = models.PositiveIntegerField(_("version"))
    fichier = models.FileField(_("fichier"), upload_to=chemin_export, storage=stockage_pieces_jointes, max_length=500)
    avec_couts = models.BooleanField(_("montre les montants"), default=False)
    tlp = models.CharField(_("diffusion (TLP)"), max_length=12, choices=TLP.choices)
    cree_le = models.DateTimeField(_("déposé le"), auto_now_add=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+", verbose_name=_("déposé par"))

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["document", "version"], name="version_unique_par_document")]
        verbose_name = _("version déposée")
        verbose_name_plural = _("versions déposées")

    def __str__(self):
        return f"{self.document} v{self.version}"

    @property
    def nom_fichier(self):
        return self.fichier.name.rsplit("/", 1)[-1]
