"""Formulaires des écrans de travail.

Chaque formulaire déclare `rangs` : la disposition des champs, rang par rang
(un tuple = des champs côte à côte). Le gabarit `espace/_formulaire.html`
s'en sert ; les widgets reçoivent ici leurs classes et types HTML5.
"""
import re
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.template.loader import render_to_string
from django.utils import timezone

from clients.models import Client, Contact, Contrat, Note, Site, TrancheDeplacement
from commercial.models import (Activite, Etape, LigneProposition, Opportunite, Piste,
                               Proposition)
from django.utils.translation import gettext as _, gettext_lazy

from .recherche import rechercher

LOGO_POIDS_MAX = 5 * 1024 * 1024  # octets reçus
LOGO_COTE_MAX = 600  # pixels : net à l'impression pour un logo de 5 cm


def controler_quantite(form, donnees, *champs):
    """Refuse une virgule dans la quantité d'un article qui se compte en unités entières.
    Une ancienne quantité qu'on ne touche pas ne bloque pas l'enregistrement."""
    article = donnees.get("article")
    if article is None:
        return
    for nom in champs or ("quantite",):
        if not {nom, "article"} & set(form.changed_data):
            continue
        try:
            article.verifier_quantite(donnees.get(nom))
        except ValidationError as e:
            form.add_error(nom, e)


def nom_utilisateur(u):
    return u.get_full_name() or u.username


class Disposition:
    rangs = None
    sections = None  # [(titre, [rangs])] : prioritaire sur `rangs`

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for champ in self.fields.values():
            if isinstance(champ, forms.ModelChoiceField) and champ.queryset.model is User:
                champ.label_from_instance = nom_utilisateur
            w = champ.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault("class", "case")
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                w.attrs.setdefault("class", "champ")
            else:
                w.attrs.setdefault("class", "champ")
            if isinstance(champ, forms.DateField):
                w.input_type = "date"
                w.format = "%Y-%m-%d"
            if isinstance(champ, forms.DecimalField):
                w.attrs.setdefault("inputmode", "decimal")
                w.attrs.setdefault("step", "any")
            if isinstance(w, forms.Textarea) and str(w.attrs.get("rows")) == "10":
                w.attrs["rows"] = 4
            if isinstance(champ, forms.ModelChoiceField) and champ.empty_label:
                champ.empty_label = "—"
            elif isinstance(champ, forms.TypedChoiceField) and champ.choices and champ.choices[0][0] == "":
                champ.choices = [("", "—")] + list(champ.choices)[1:]

    def _rangs(self, rangs):
        return [[self[n] for n in (r if isinstance(r, (tuple, list)) else (r,))] for r in rangs]

    def blocs(self):
        if self.sections:
            return [(titre, self._rangs(r)) for titre, r in self.sections]
        return [("", self._rangs(self.rangs or list(self.fields)))]


class ChampLogo(forms.ClearableFileInput):
    """Fichier image avec, s'il existe déjà, le logo actuel et une case pour le retirer."""
    template_name = "espace/_champ_logo.html"
    clear_checkbox_label = gettext_lazy("Retirer ce logo")

    def is_initial(self, value):
        return bool(value and getattr(value, "source", None))

    def _render(self, template_name, context, renderer=None):  # gabarit du projet, pas ceux de django.forms
        return render_to_string(template_name, context)


class ClientForm(Disposition, forms.ModelForm):
    class Meta:
        model = Client
        fields = ["categorie", "statut", "cesu", "nom", "code", "email", "telephone", "siren", "secteur",
                  "effectif", "duns", "compte_apple", "source", "apporteur", "responsable", "reference_externe",
                  "notes", "note_privee", "carbone_portail"]
        widgets = {"duns": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "123456789"}),
                   # Montré seulement pour un particulier (crm.js) ; masqué, il n'est pas envoyé.
                   "cesu": forms.CheckboxInput(attrs={"data-si-champ": "categorie", "data-si-valeur": "particulier"})}
    sections = [
        (gettext_lazy("Identité"), [("categorie", "statut"), ("cesu",), ("nom", "code"), ("email", "telephone")]),
        (gettext_lazy("Portail support"), ["domaines", "carbone_portail"]),
        (gettext_lazy("Entreprise"), [("siren", "secteur", "effectif"), ("duns", "compte_apple"), ("logo",)]),
        (gettext_lazy("Suivi commercial"), [("source", "apporteur"), ("responsable", "reference_externe")]),
        (gettext_lazy("Notes"), ["notes"]),
        (gettext_lazy("Note privée"), ["note_privee"]),
    ]

    domaines = forms.CharField(
        label=gettext_lazy("Domaines mail"), required=False, max_length=1000,
        widget=forms.TextInput(attrs={"placeholder": gettext_lazy("duval.fr, menuiserie-duval.com"), "autocomplete": "off"}),
        help_text=gettext_lazy("Séparés par des virgules. Une personne qui écrit depuis ces domaines est reconnue comme "
                  "collaborateur du client et peut créer son compte sur le portail. Jamais gmail.com, orange.fr…"))
    logo = forms.FileField(
        label=gettext_lazy("Logo"), required=False,
        widget=ChampLogo(attrs={"accept": "image/png,image/jpeg,image/webp"}),
        help_text=gettext_lazy("PNG, JPEG ou WebP, de préférence sur fond transparent ou blanc. Affiché dans la liste "
                               "des clients, sur la fiche et sur les articles d'aide réservés à ce seul client. "
                               "Le fichier est rangé dans le dossier du client."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categorie"].required = True
        self.fields["note_privee"].widget.attrs["rows"] = 4
        # Le responsable du compte est son commercial : les demandes de changement hors contrat
        # lui arrivent dans le pipeline.
        from django.db.models import Q
        from droits.modules import utilisateurs_du_module
        champ = self.fields["responsable"]
        champ.label = "commercial"
        champ.help_text = _("Reçoit dans le pipeline les demandes de changement hors contrat de ce client.")
        actuel = self.instance.responsable_id if self.instance.pk else None
        champ.queryset = User.objects.filter(
            Q(pk__in=utilisateurs_du_module("commercial").values("pk")) | Q(pk=actuel)).order_by(
            "first_name", "username")
        if self.instance.pk:
            self.fields["logo"].initial = getattr(self.instance, "logo", None)
            self.fields["domaines"].initial = ", ".join(self.instance.domaines_mail.values_list("domaine", flat=True))

    def clean_logo(self):
        """None : inchangé. False : à retirer. Sinon : champs de LogoClient."""
        fichier = self.cleaned_data.get("logo")
        if fichier is False or "logo" not in self.files:
            return False if fichier is False else None
        from support import images_article
        try:
            if fichier.size > LOGO_POIDS_MAX:
                raise images_article.ImageRefusee("taille")
            original = fichier.read()
            octets, type_mime, _taille = images_article.reencoder(original, cote_max=LOGO_COTE_MAX)
            if type_mime == "image/gif":
                raise images_article.ImageRefusee("format")
        except images_article.ImageRefusee:
            raise ValidationError(_("Logo refusé : il faut un fichier PNG, JPEG ou WebP de 5 Mo au plus.")) from None
        return {"contenu": octets, "type_mime": type_mime, "original": original, "a_deposer": True}

    def clean_domaines(self):
        from clients.models import DomaineMail, normaliser_domaine
        vus, erreurs = [], []
        for brut in re.split(r"[\s,;]+", self.cleaned_data["domaines"]):
            d = normaliser_domaine(brut)
            if not d or d in vus:
                continue
            try:
                DomaineMail(domaine=d).clean()
            except ValidationError as e:
                erreurs += e.message_dict["domaine"]
                continue
            autre = DomaineMail.objects.filter(domaine=d).select_related("client").first()
            if autre and autre.client_id != self.instance.pk:
                c = autre.client
                erreurs.append(_("%(d)s est déjà le domaine de %(nom)s (%(code_client)s).") % {"d": d, "nom": c.nom, "code_client": c.code_client})
                continue
            vus.append(d)
        if erreurs:
            raise ValidationError(erreurs)
        return vus

    def save(self, commit=True):
        client = super().save(commit=commit)
        if commit:
            self.enregistrer_domaines(client)
            self.enregistrer_logo(client)
        return client

    def enregistrer_logo(self, client):
        from clients.models import LogoClient
        logo = self.cleaned_data.get("logo")
        if logo is False:
            LogoClient.objects.filter(client=client).delete()
        elif logo:
            LogoClient.objects.update_or_create(client=client, defaults=logo)

    def enregistrer_domaines(self, client):
        from clients.models import DomaineMail
        voulus = self.cleaned_data.get("domaines") or []
        client.domaines_mail.exclude(domaine__in=voulus).delete()
        for d in voulus:
            DomaineMail.objects.get_or_create(client=client, domaine=d)


class ClientCreationForm(ClientForm):
    """Nouveau client : l'adresse du siège (ou du domicile) crée le premier site."""
    adresse = forms.CharField(label=gettext_lazy("Adresse"), max_length=200, required=False)
    code_postal = forms.CharField(label=gettext_lazy("Code postal"), max_length=10, required=False)
    commune = forms.CharField(label=gettext_lazy("Commune"), max_length=100, required=False)
    sections = ClientForm.sections[:2] + [
        (gettext_lazy("Adresse principale"), [("adresse",), ("code_postal", "commune")]),
    ] + ClientForm.sections[2:]


class NotePriveeForm(forms.ModelForm):
    """Bloc « Note privée » de la fiche, enregistré sans passer par le formulaire complet."""
    class Meta:
        model = Client
        fields = ["note_privee"]
        widgets = {"note_privee": forms.Textarea(attrs={
            "class": "champ", "rows": 5, "aria-label": gettext_lazy("Note privée"),
            "placeholder": gettext_lazy("Ce que l'équipe doit savoir sur ce client et qui ne sort jamais du PSA.")})}


class SiteForm(Disposition, forms.ModelForm):
    class Meta:
        model = Site
        fields = ["nom", "adresse", "code_postal", "commune", "distance_ar_km", "peage_ar",
                  "montagne", "notes_acces"]
    rangs = [("nom",), ("adresse",), ("code_postal", "commune"),
             ("distance_ar_km", "peage_ar"), ("montagne",), ("notes_acces",)]


class ContactForm(Disposition, forms.ModelForm):
    class Meta:
        model = Contact
        fields = ["prenom", "nom", "role", "email", "telephone", "mobile", "clients"]
        widgets = {"clients": forms.SelectMultiple(attrs={"size": 6})}
    rangs = [("prenom", "nom"), ("role",), ("email",), ("telephone", "mobile"), ("clients",)]


def contact_du_client(form, donnees, nom="contact"):
    """Refuse un contact d'une autre entreprise. Un ancien couple client-contact laissé tel quel passe."""
    contact, client = donnees.get(nom), donnees.get("client")
    if not contact or not client or not {nom, "client"} & set(form.changed_data):
        return
    if not contact.clients.filter(pk=client.pk).exists():
        form.add_error(nom, _("%(contact)s n'est pas un contact de %(client)s.") % {"contact": contact, "client": client})


class ContratForm(Disposition, forms.ModelForm):
    class Meta:
        model = Contrat
        fields = ["client", "type", "intitule", "debut", "fin", "heures_incluses", "montant_ht", "taux_horaire_ht",
                  "distance_seule", "minutes_par_utilisateur", "utilisateurs_inclus", "temps_inclus_depuis"]
        widgets = {"distance_seule": forms.CheckboxInput(attrs={"data-si-champ": "type", "data-si-valeur": "heures"})}
    rangs = [("client",), ("type", "intitule"), ("debut", "fin"), ("heures_incluses", "montant_ht"),
             ("distance_seule",), ("minutes_par_utilisateur", "utilisateurs_inclus", "temps_inclus_depuis"),
             ("taux_horaire_ht",)]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        rechercher(self, "client", "clients")
        for nom in ("minutes_par_utilisateur", "utilisateurs_inclus", "temps_inclus_depuis"):
            self.fields[nom].widget.attrs.update({"data-si-champ": "type", "data-si-valeur": "maintenance"})


class NoteForm(Disposition, forms.ModelForm):
    class Meta:
        model = Note
        fields = ["type", "date", "texte"]
        widgets = {"texte": forms.Textarea(attrs={"rows": 2, "placeholder": gettext_lazy("Ce qui s'est dit, décidé, fait…")})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].initial = timezone.localdate()


class PisteForm(Disposition, forms.ModelForm):
    class Meta:
        model = Piste
        fields = ["nom", "societe", "client", "contact_nom", "email", "telephone", "source",
                  "statut", "motif_ecart", "score", "besoin", "responsable"]
        widgets = {"score": forms.NumberInput(attrs={"min": 0, "max": 100, "step": 5})}
    sections = [
        (gettext_lazy("La demande"), [("nom",), ("besoin",), ("source", "score")]),
        (gettext_lazy("Qui"), [("societe", "client"), ("contact_nom",), ("email", "telephone")]),
        (gettext_lazy("Suivi"), [("statut", "responsable"), ("motif_ecart",)]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        rechercher(self, "client", "clients")


class OpportuniteForm(Disposition, forms.ModelForm):
    class Meta:
        model = Opportunite
        fields = ["client", "intitule", "etape", "contact", "montant_ht", "montant_mensuel",
                  "probabilite", "cloture_prevue", "concurrents", "motif_perte", "responsable",
                  "notes"]
    sections = [
        (gettext_lazy("L'affaire"), [("intitule",), ("client", "contact"), ("etape", "probabilite"),
                       ("cloture_prevue", "responsable")]),
        (gettext_lazy("Montants"), [("montant_ht", "montant_mensuel")]),
        (gettext_lazy("Contexte"), [("concurrents",), ("motif_perte",), ("notes",)]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        rechercher(self, "client", "clients")
        rechercher(self, "contact", "contacts", depend="client")
        self.fields["contact"].help_text = _("Seuls les contacts du client choisi sont proposés.")
        self.fields["etape"].initial = Etape.objects.filter(nature=Etape.Nature.EN_COURS).first()
        ref = self.instance.proposition_de_reference if self.instance.pk else None
        if ref:
            for nom in ("montant_ht", "montant_mensuel"):
                self.fields[nom].disabled = True
            self.fields["montant_ht"].help_text = (
                _("Repris du devis %(numero)s (v%(version)s). Pour les changer, modifier le devis ou en créer une nouvelle version.") % {"numero": ref.numero, "version": ref.version})

    def clean(self):
        donnees = super().clean()
        contact_du_client(self, donnees)
        return donnees


class PropositionForm(Disposition, forms.ModelForm):
    class Meta:
        model = Proposition
        fields = ["objet", "validite", "conditions"]
    rangs = [("objet", "validite"), ("conditions",)]


class LigneForm(Disposition, forms.ModelForm):
    class Meta:
        model = LigneProposition
        fields = ["prestation", "article", "libelle", "description", "quantite", "prix_unitaire", "remise",
                  "recurrent", "detail_calcul", "deplacement"]
        # Prestation et article se choisissent dans un seul champ de recherche (gabarit _ligne.html).
        widgets = {"detail_calcul": forms.HiddenInput, "prestation": forms.HiddenInput, "article": forms.HiddenInput,
                   "deplacement": forms.HiddenInput,
                   "description": forms.Textarea(attrs={
                       "class": "champ champ--precisions", "rows": 1, "data-precisions": "",
                       "placeholder": gettext_lazy("Précisions (facultatif)"), "aria-label": gettext_lazy("Précisions")})}

    def __init__(self, *args, cesu=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.cesu = cesu
        # Le choix déjà enregistré reste valable même si l'article ou la prestation a été désactivé depuis.
        for nom in ("article", "prestation"):
            actuel = getattr(self.instance, f"{nom}_id", None)
            champ = self.fields[nom]
            champ.queryset = champ.queryset.filter(Q(actif=True) | Q(pk=actuel))
        for nom, texte in (("libelle", _("Libellé")), ("quantite", _("Quantité")),
                           ("prix_unitaire", _("Prix unitaire HT")), ("remise", _("Remise %"))):
            self.fields[nom].widget.attrs["aria-label"] = texte
        for nom in ("quantite", "prix_unitaire", "remise"):
            self.fields[nom].widget.attrs["class"] = "champ champ--nombre"
        self.fields["libelle"].required = False
        self.fields["prix_unitaire"].required = False

    @property
    def choix(self):
        """Article ou prestation déjà choisi (même après une erreur de saisie) : texte de la recherche."""
        for nom in ("article", "prestation"):
            valeur = self[nom].value()
            if str(valeur or "").isdigit():
                return self.fields[nom].queryset.filter(pk=valeur).first()
        return None

    @property
    def quantite_entiere(self):
        article = self.choix
        return article is not None and not getattr(article, "quantite_decimale", True)

    def clean(self):
        d = super().clean()
        controler_quantite(self, d)
        p = d.get("prestation")
        if p:
            d["libelle"] = d.get("libelle") or p.libelle
            if d.get("prix_unitaire") in (None, ""):
                d["prix_unitaire"] = p.prix_unitaire
            d["recurrent"] = d.get("recurrent") or p.recurrent
        a = d.get("article")
        if a or p or not self.cesu:
            d["deplacement"] = False  # la ligne de trajet a été remplacée par un article, ou le client n'est plus CESU
        if a and self.cesu and (a.heures_distance
                                or a.reference == settings.FACTURATION_ARTICLE_TRANCHE_PARTICULIER):
            raise ValidationError(_("« %(article)s » ne relève pas du CESU : l'assistance à distance se vend au "
                                    "forfait, depuis les contrats de la fiche client.") % {"article": a.libelle})
        if not a:
            d["detail_calcul"] = ""
        if a:
            d["libelle"] = d.get("libelle") or a.libelle
            d["recurrent"] = d.get("recurrent") or a.recurrent
            try:
                r = a.calculer_prix(d.get("quantite") or 1)
            except ValidationError as e:
                r = None
                if d.get("prix_unitaire") in (None, ""):
                    self.add_error("prix_unitaire", " ".join(e.messages))
            if r:
                if d.get("prix_unitaire") in (None, ""):
                    d["prix_unitaire"] = r["prix_unitaire"]
                    if r["suffixe"] and d.get("quantite") != r["quantite"]:
                        d["quantite"] = r["quantite"]
                        if not d["libelle"].endswith(r["suffixe"]):
                            d["libelle"] = d["libelle"] + r["suffixe"]
                    if a.mode_tarif != a.ModeTarif.UNITAIRE:
                        d["detail_calcul"] = r["detail"][:300]
        if not d.get("libelle"):
            self.add_error("libelle", _("Choisir une prestation ou saisir un libellé."))
        if d.get("prix_unitaire") in (None, ""):
            self.add_error("prix_unitaire", _("Indiquer un prix."))
        return d


LignesFormSet = forms.inlineformset_factory(
    Proposition, LigneProposition, form=LigneForm, extra=1, can_delete=True)


class ActiviteForm(Disposition, forms.ModelForm):
    class Meta:
        model = Activite
        fields = ["type", "objet", "echeance", "client", "opportunite", "resultat", "fait"]
        widgets = {"resultat": forms.Textarea(attrs={"rows": 3})}
    rangs = [("type", "echeance"), ("objet",), ("client", "opportunite"), ("resultat",), ("fait",)]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["opportunite"].queryset = Opportunite.objects.select_related("client")
        rechercher(self, "client", "clients")
        rechercher(self, "opportunite", "affaires", depend="client")


class ActiviteRapideForm(Disposition, forms.ModelForm):
    """Ajout d'une relance depuis une fiche (client, affaire, piste)."""
    class Meta:
        model = Activite
        fields = ["type", "objet", "echeance"]
        widgets = {"objet": forms.TextInput(attrs={"placeholder": gettext_lazy("Rappeler pour…")})}


class CalculDeplacementForm(Disposition, forms.Form):
    distance = forms.DecimalField(label=gettext_lazy("Distance aller-retour (km)"), min_value=0,
                                  max_digits=6, decimal_places=1)
    peage = forms.DecimalField(label=gettext_lazy("Péage aller-retour (€)"), min_value=0, required=False,
                               max_digits=6, decimal_places=2)
    montagne = forms.BooleanField(label=gettext_lazy("Commune en montagne (majoration)"), required=False)
    particulier = forms.BooleanField(label=gettext_lazy("Client particulier (prix TTC)"), required=False)
    rangs = [("distance", "peage"), ("montagne",), ("particulier",)]


class HorsZoneForm(Disposition, forms.Form):
    """Prix d'une ligne de la grille des déplacements. Vide = sur devis, 0 = gratuit."""
    prix_particulier = forms.DecimalField(label=gettext_lazy("Prix particuliers TTC"), min_value=0, required=False,
                                          max_digits=7, decimal_places=2)
    minimum = forms.DecimalField(label=gettext_lazy("Minimum sur place, particuliers (heures)"), min_value=0,
                                 max_value=24, required=False, max_digits=4, decimal_places=2)
    prix = forms.DecimalField(label=gettext_lazy("Prix entreprises HT"), min_value=0, required=False,
                              max_digits=7, decimal_places=2)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nom in ("prix_particulier", "prix"):
            self.fields[nom].widget.attrs["placeholder"] = _("Sur devis")
        for champ in self.fields.values():
            champ.widget.attrs["aria-label"] = champ.label

    @staticmethod
    def valeurs(tranche):
        return {"aller": tranche.jusqu_a_aller, "prix_particulier": tranche.prix_particulier,
                "minimum": tranche.minimum_heures, "prix": tranche.prix}

    def tranche(self):
        d = self.cleaned_data
        aller = d.get("aller")
        return TrancheDeplacement(
            jusqu_a_km=int(aller * 2) if aller else None, prix_particulier=d["prix_particulier"], prix=d["prix"],
            minimum_particulier_min=round(d["minimum"] * 60) if d["minimum"] else None)


class ZoneForm(HorsZoneForm):
    aller = forms.DecimalField(label=gettext_lazy("Distance aller, moins de (km)"), min_value=Decimal("0.5"),
                               max_digits=6, decimal_places=1, required=False)
    field_order = ["aller"]

    def clean_aller(self):
        aller = self.cleaned_data["aller"]
        if aller is not None and aller * 2 != int(aller * 2):
            raise ValidationError(_("Au demi-kilomètre près : 7,5 par exemple."))
        return aller

    def clean(self):
        d = super().clean()
        if d.get("aller") is None and "aller" not in self.errors and any(v is not None for v in d.values()):
            self.add_error("aller", _("Indiquer la distance, ou vider toute la ligne pour la retirer."))
        return d


class BaseZonesFormSet(forms.BaseFormSet):
    def clean(self):
        distances = [f.cleaned_data.get("aller") for f in self.forms if hasattr(f, "cleaned_data")]
        distances = [d for d in distances if d is not None]
        if len(distances) != len(set(distances)):
            raise ValidationError(_("Deux lignes ont la même distance."))

    def tranches(self):
        return [f.tranche() for f in self.forms if f.cleaned_data.get("aller")]


ZonesFormSet = forms.formset_factory(ZoneForm, formset=BaseZonesFormSet, extra=2)
