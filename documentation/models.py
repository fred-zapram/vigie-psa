"""Documentation permanente des clients et journal des accès aux secrets.

Aucun secret n'est stocké ici : le texte ne contient que des références
{{secret:cle}} vers un élément du coffre 1Password du client (voir onepassword.py).
"""
import re
import unicodedata

from django.conf import settings
from django.db import models, transaction

from clients.models import Client

from . import plan, rendu
from .modeles_depart import MODELES, lignes
from django.utils.translation import gettext as _, gettext_lazy


def nom_coffre(client):
    """Nom par défaut du coffre 1Password d'un client : « <code client> - <nom> »
    (ex. « CU2701-0001 - Menuiserie Duval »). « / » et « " » sont
    remplacés, car ils casseraient les références op:// et les filtres de 1Password Connect."""
    nom = re.sub(r"\s+", " ", re.sub(r'[/"\\]', " ", str(client.nom))).strip()
    if client.code_client:
        return f"{client.code_client} - {nom}" if nom else client.code_client
    return f"Client {ascii_simple(client.nom)}"  # nom de coffre : jamais traduit


def ascii_simple(texte):
    t = unicodedata.normalize("NFD", str(texte)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 _.-]", " ", t)).strip()


class LigneDePlan(models.Model):
    """Une ligne d'un plan : partie › chapitre › section. Une section sans titre porte le texte
    rangé directement sous le chapitre. L'ordre se change par structure.Plan, jamais à la main."""
    cle = models.SlugField(max_length=40)
    partie = models.CharField(gettext_lazy("partie"), max_length=60)
    chapitre = models.CharField(gettext_lazy("chapitre"), max_length=120)
    titre = models.CharField(gettext_lazy("section"), max_length=120, blank=True)
    ordre = models.PositiveIntegerField(default=0)
    aide = models.CharField(gettext_lazy("ce qu'on y met"), max_length=200, blank=True)
    contenu = models.TextField(blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.intitule

    @property
    def intitule(self):
        return self.titre or self.chapitre


class ModeleDocumentation(models.Model):
    """Plan type proposé au moment de commencer la documentation d'un client."""
    class Sensibilite(models.TextChoices):
        COURANTE = "courante", gettext_lazy("Données courantes")
        SENSIBLE = "sensible", gettext_lazy("Données sensibles")

    class Niveau(models.TextChoices):
        SIMPLE = "simple", gettext_lazy("Lecteur non technique")
        TECHNIQUE = "technique", gettext_lazy("Lecteur technique")

    nom = models.CharField(gettext_lazy("nom"), max_length=80, unique=True)
    pour_qui = models.CharField(gettext_lazy("pour qui"), max_length=120, blank=True)
    description = models.CharField(gettext_lazy("description"), max_length=250, blank=True)
    categories = models.JSONField(gettext_lazy("conseillé pour"), default=list, blank=True)
    sensibilite = models.CharField(gettext_lazy("données du client"), max_length=10, blank=True,
                                   choices=Sensibilite.choices)
    niveau = models.CharField(gettext_lazy("niveau du lecteur"), max_length=10, blank=True, choices=Niveau.choices)
    actif = models.BooleanField(gettext_lazy("proposé"), default=True)
    ordre = models.PositiveIntegerField(default=100)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = gettext_lazy("modèle de documentation")
        verbose_name_plural = gettext_lazy("modèles de documentation")

    def __str__(self):
        return self.nom

    @classmethod
    def conseille(cls, client, sensibilite="", niveau=""):
        """Le modèle proposé d'office : celui du type de client, sinon celui des PME. Si on précise la
        sensibilité des données ou le niveau du lecteur, ces réponses passent avant le type de client."""
        actifs = list(cls.objects.filter(actif=True))
        souhait = client.categorie or ("particulier" if client.est_particulier else "pme")
        if sensibilite or niveau:
            def points(m):
                total = 1 if souhait in m.categories else 0
                for voulu, valeur in ((sensibilite, m.sensibilite), (niveau, m.niveau)):
                    if voulu and valeur:  # un modèle sans indication convient à tous : ni bonus ni malus
                        total += 3 if voulu == valeur else -3
                return total
            return max(actifs, key=points, default=None)  # à égalité, le premier dans l'ordre des modèles
        for categorie in (souhait, "pme"):
            for m in actifs:
                if categorie in m.categories:
                    return m
        return actifs[0] if actifs else None


class SectionModele(LigneDePlan):
    """Section d'un modèle ; `contenu` est la trame proposée au rédacteur."""
    modele = models.ForeignKey(ModeleDocumentation, on_delete=models.CASCADE, related_name="sections")

    class Meta:
        ordering = ["ordre", "id"]
        constraints = [models.UniqueConstraint(fields=["modele", "cle"], name="section_unique_par_modele")]
        verbose_name = gettext_lazy("section de modèle")
        verbose_name_plural = gettext_lazy("sections de modèle")

    @property
    def trame(self):
        return self.contenu


class Documentation(models.Model):
    class TLP(models.TextChoices):
        CLEAR = "clear", "TLP:CLEAR"
        GREEN = "green", "TLP:GREEN"
        AMBER = "amber", "TLP:AMBER"
        AMBERSTRICT = "amberstrict", "TLP:AMBER+STRICT"
        RED = "red", "TLP:RED"

    client = models.OneToOneField(Client, on_delete=models.CASCADE, related_name="documentation")
    modele = models.ForeignKey(ModeleDocumentation, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="documentations", verbose_name=gettext_lazy("modèle de documentation"))
    tlp = models.CharField(gettext_lazy("diffusion (TLP)"), max_length=12, choices=TLP.choices, default=TLP.RED)
    coffre_1password = models.CharField(
        gettext_lazy("coffre 1Password"), max_length=100, blank=True,
        help_text="Nom du coffre du client dans 1Password. Vide : « <code client> - <nom> », ex. « CU2701-0001 - Menuiserie Duval ».")
    image_disque = models.CharField(
        gettext_lazy("image disque des secrets"), max_length=80, blank=True,
        help_text="Nom du volume lu par \\importpassword. Vide : <code client>-IDs, ex. CUAAMM-0001-IDs.")
    # Date de la dernière modification contenue dans le PDF déposé (tâche documentation_deposer).
    pdf_depose_pour = models.DateTimeField(gettext_lazy("PDF déposé, modification du"), null=True, blank=True, editable=False)
    cree_le = models.DateTimeField(gettext_lazy("créée le"), auto_now_add=True)
    modifie_le = models.DateTimeField(gettext_lazy("modifiée le"), auto_now=True)

    class Meta:
        verbose_name = "documentation"
        verbose_name_plural = "documentations"

    def __str__(self):
        return (_("Documentation · %(client)s") % {"client": self.client})

    @classmethod
    def pour(cls, client, modele=None):
        """La documentation du client, créée au premier accès avec `modele` (à défaut, le conseillé)."""
        with transaction.atomic():
            doc, cree = cls.objects.get_or_create(client=client)
            if cree:
                doc.modele = modele or ModeleDocumentation.conseille(client)
                doc.save(update_fields=["modele"])
                if doc.modele:
                    sections = [Section.depuis(s, doc) for s in doc.modele.sections.all()]
                else:  # aucun modèle actif : le plan complet livré avec le logiciel
                    sections = [Section(documentation=doc, cle=cle, partie=p, chapitre=c, titre=t, aide=a, ordre=i * 10)
                                for i, (cle, p, c, t, a) in enumerate(lignes(MODELES[0]))]
                Section.objects.bulk_create(sections)
        return doc

    @property
    def coffre(self):
        if self.coffre_1password:
            return self.coffre_1password
        return nom_coffre(self.client)

    @property
    def volume(self):
        if self.image_disque:
            return self.image_disque
        if self.client.code_client:
            return f"{self.client.code_client}-IDs"
        mots = ascii_simple(self.client.nom).replace("-", " ").replace(".", " ").split()
        return "".join(m[:1].upper() + m[1:].lower() for m in mots) + "-IDs"

    def reference(self, cle, champ="password"):
        return f"op://{self.coffre}/{cle}/{champ}"

    def references(self):
        cles = []
        for s in self.sections.all():
            cles += rendu.references(s.contenu)
        return list(dict.fromkeys(cles))

    def derniere_modification(self):
        """Dernier changement du texte, du plan ou des réglages."""
        return max([self.modifie_le, *(s.modifie_le for s in self.sections.all())])

    def a_completer(self):
        """Sections où il manque quelque chose : zones [[à compléter]], puis sections vides."""
        sections = list(self.sections.all())
        return ([s for s in sections if s.etat == "a_completer"], [s for s in sections if s.etat == "vide"])

    def avancement(self):
        etats = [s.etat for s in self.sections.all()]
        total = len(etats) or 1
        redigees, a_completer = etats.count("redigee"), etats.count("a_completer")
        return {"total": len(etats), "redigees": redigees, "a_completer": a_completer,
                "vides": etats.count("vide"), "pourcent": round((redigees + a_completer / 2) * 100 / total)}


class Section(LigneDePlan):
    documentation = models.ForeignKey(Documentation, on_delete=models.CASCADE, related_name="sections")
    trame = models.TextField(gettext_lazy("trame"), blank=True)
    modifie_le = models.DateTimeField(gettext_lazy("modifiée le"), auto_now=True)
    modifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+", editable=False)

    class Meta:
        ordering = ["ordre", "id"]
        constraints = [models.UniqueConstraint(fields=["documentation", "cle"], name="section_unique_par_doc")]

    @classmethod
    def depuis(cls, s, documentation):
        """Copie vide d'une section de modèle dans la documentation d'un client."""
        return cls(documentation=documentation, cle=s.cle, partie=s.partie, chapitre=s.chapitre, titre=s.titre,
                   ordre=s.ordre, aide=s.aide, trame=s.contenu)

    @property
    def etat(self):
        return rendu.etat(self.contenu)

    @property
    def manques(self):
        return rendu.manques(self.contenu)


class SectionSupprimee(LigneDePlan):
    """Corbeille : le texte d'une section retirée du plan, tant qu'il n'est pas effacé."""
    documentation = models.ForeignKey(Documentation, on_delete=models.CASCADE, related_name="corbeille")
    trame = models.TextField(blank=True)
    supprimee_le = models.DateTimeField(gettext_lazy("supprimée le"), auto_now_add=True)
    supprimee_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                      related_name="+", editable=False, verbose_name=gettext_lazy("supprimée par"))

    class Meta:
        ordering = ["-supprimee_le", "-id"]
        verbose_name = gettext_lazy("section supprimée")
        verbose_name_plural = gettext_lazy("sections supprimées")


class AccesSecret(models.Model):
    """Journal : qui a affiché ou copié quel secret, ou généré le PDF, quand. Jamais la valeur."""
    class Action(models.TextChoices):
        AFFICHAGE = "affichage", gettext_lazy("Secret affiché")
        COPIE = "copie", gettext_lazy("Secret copié")
        ECHEC = "echec", gettext_lazy("Échec de lecture")
        PDF = "pdf", gettext_lazy("PDF interne généré")
        PDF_CLIENT = "pdf_client", gettext_lazy("Copie client chiffrée générée")

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="acces_secrets")
    cle = models.CharField(gettext_lazy("clé"), max_length=120)
    action = models.CharField(max_length=10, choices=Action.choices)
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                    related_name="+")
    adresse_ip = models.GenericIPAddressField(null=True, blank=True)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = gettext_lazy("accès à un secret")
        verbose_name_plural = gettext_lazy("journal des accès aux secrets")
