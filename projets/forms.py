from django import forms
from django.contrib.auth import get_user_model

from espace.forms import Disposition, nom_utilisateur

from .models import AgendaPlanning, ModeleProjet, ModeleTache, Projet, SaisieTempsTache, Tache
from django.utils.translation import gettext as _, gettext_lazy


def equipe():
    return get_user_model().objects.filter(is_active=True, is_staff=True).order_by("first_name", "username")


class ProjetForm(Disposition, forms.ModelForm):
    modeles = forms.ModelMultipleChoiceField(
        ModeleProjet.objects.filter(actif=True), required=False, widget=forms.CheckboxSelectMultiple,
        label=gettext_lazy("Modèles de tâches à appliquer"))
    importer_lignes = forms.BooleanField(
        required=False, initial=True, label=gettext_lazy("Une tâche par ligne de service ou d'intervention du bon de commande"))

    class Meta:
        model = Projet
        fields = ["nom", "client", "bon_commande", "responsable", "membres", "date_debut", "date_fin_prevue",
                  "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "membres": forms.CheckboxSelectMultiple(attrs={"class": "case"})}

    rangs = ["nom", ("client", "bon_commande"), ("responsable", "date_debut", "date_fin_prevue"), "membres",
             "description"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from commandes.models import BonCommande
        self.fields["responsable"].queryset = equipe()
        self.fields["membres"].queryset = equipe()
        bcs = BonCommande.objects.exclude(statut=BonCommande.Statut.ANNULE).select_related("client")
        client_id = self.initial.get("client") or (self.instance.client_id if self.instance.pk else None)
        if client_id:
            bcs = bcs.filter(client_id=getattr(client_id, "pk", client_id))
        self.fields["bon_commande"].queryset = bcs
        self.fields["bon_commande"].label_from_instance = lambda bc: f"{bc.numero} · {bc.objet or bc.client}"
        if self.instance.pk:
            del self.fields["modeles"], self.fields["importer_lignes"]

    def clean(self):
        donnees = super().clean()
        bc, client = donnees.get("bon_commande"), donnees.get("client")
        if bc and client and bc.client_id != client.pk:
            self.add_error("bon_commande", _("Ce bon de commande est celui d'un autre client."))
        elif bc and ("bon_commande" in self.changed_data or not self.instance.pk):
            # Un seul projet par devis (donc par bon de commande), projets annulés mis à part.
            deja = bc.projets.exclude(pk=self.instance.pk).exclude(statut=Projet.Statut.ANNULE).first()
            if deja:
                self.add_error("bon_commande", _("Ce bon de commande a déjà son projet : %(numero)s.") % {"numero": deja.numero})
        debut, fin = donnees.get("date_debut"), donnees.get("date_fin_prevue")
        if debut and fin and fin < debut:
            self.add_error("date_fin_prevue", _("La fin prévue précède le début."))
        return donnees


class TacheRapideForm(forms.ModelForm):
    """Ajout d'une tâche en une ligne, depuis la fiche du projet."""
    class Meta:
        model = Tache
        fields = ["titre", "etape", "assigne", "echeance"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigne"].queryset = equipe()
        # Prénom et nom, jamais l'identifiant du fournisseur d'identité (username = clé OIDC).
        self.fields["assigne"].label_from_instance = nom_utilisateur
        self.fields["assigne"].empty_label = _("Personne")
        self.fields["echeance"].widget.input_type = "date"
        for nom, champ in self.fields.items():
            champ.widget.attrs["class"] = "champ"
            champ.widget.attrs["aria-label"] = champ.label
        self.fields["titre"].widget.attrs["placeholder"] = _("Nouvelle tâche…")
        self.fields["etape"].widget.attrs["placeholder"] = _("Étape")
        self.fields["etape"].widget.attrs["list"] = "etapes"


class TacheForm(Disposition, forms.ModelForm):
    class Meta:
        model = Tache
        fields = ["titre", "etape", "statut", "priorite", "assigne", "debut", "heure", "echeance", "estimation_min",
                  "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 5}),
                   "heure": forms.TimeInput(format="%H:%M", attrs={"type": "time"})}

    rangs = ["titre", ("etape", "statut", "priorite"), ("assigne", "estimation_min"), ("debut", "heure", "echeance"),
             "description"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigne"].queryset = equipe()
        self.fields["etape"].widget.attrs["list"] = "etapes"

    def clean(self):
        donnees = super().clean()
        debut, echeance = donnees.get("debut"), donnees.get("echeance")
        if debut and echeance and echeance < debut:
            self.add_error("echeance", _("L'échéance précède le début."))
        return donnees


class SaisieTempsForm(forms.ModelForm):
    duree = forms.CharField(label=gettext_lazy("Durée"), max_length=12,
                            help_text=gettext_lazy("En minutes (45) ou en heures (1h30, 1,5 h)."))

    class Meta:
        model = SaisieTempsTache
        fields = ["date", "description"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].widget.input_type = "date"
        self.fields["date"].widget.format = "%Y-%m-%d"
        for nom, champ in self.fields.items():
            champ.widget.attrs["class"] = "champ"
            champ.widget.attrs["aria-label"] = champ.label
        self.fields["duree"].widget.attrs["placeholder"] = "1h30"
        self.fields["description"].widget.attrs["placeholder"] = _("Ce qui a été fait")

    def clean_duree(self):
        minutes = lire_duree(self.cleaned_data["duree"])
        if not minutes:
            raise forms.ValidationError(_("Durée illisible : écrire 45, 45 min, 1h30 ou 1,5 h."))
        if minutes > 24 * 60:
            raise forms.ValidationError(_("Plus de 24 heures sur une seule saisie : la découper par jour."))
        return minutes

    def save(self, commit=True):
        self.instance.duree_min = self.cleaned_data["duree"]
        return super().save(commit)


def lire_duree(texte):
    """« 45 », « 45 min », « 1h30 », « 1 h », « 1,5 h », « 2.25h » → minutes, ou None."""
    import re
    t = (texte or "").strip().lower().replace(" ", "").replace(",", ".")
    m = re.fullmatch(r"(\d+)h(\d{1,2})?(min)?", t)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2) or 0)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)h", t)
    if m:
        return round(float(m.group(1)) * 60)
    m = re.fullmatch(r"(\d+)(?:min|mn|m)?", t)
    if m:
        return int(m.group(1))
    return None


class ModeleProjetForm(Disposition, forms.ModelForm):
    class Meta:
        model = ModeleProjet
        fields = ["nom", "description", "actif"]
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}

    rangs = ["nom", "description", "actif"]


class ModeleTacheForm(forms.ModelForm):
    class Meta:
        model = ModeleTache
        fields = ["titre", "etape", "estimation_min", "decalage_jours", "ordre"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for nom, champ in self.fields.items():
            champ.widget.attrs["class"] = "champ" + (" champ--nombre" if nom != "titre" and nom != "etape" else "")
            champ.widget.attrs["aria-label"] = champ.label
        self.fields["etape"].widget.attrs["list"] = "etapes"


ModeleTachesFormSet = forms.inlineformset_factory(
    ModeleProjet, ModeleTache, form=ModeleTacheForm, extra=3, can_delete=True)


class AgendaPlanningForm(Disposition, forms.ModelForm):
    """Réglage de l'agenda d'une personne, selon le fournisseur d'agenda de l'entreprise."""
    class Meta:
        model = AgendaPlanning
        fields = ["identifiant", "agenda", "actif"]

    def __init__(self, *args, fournisseur=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fournisseur = fournisseur
        f = fournisseur
        if f is None or not f.libelle_identifiant:
            del self.fields["identifiant"]
        else:
            self.fields["identifiant"].label = f.libelle_identifiant
            if f.code == "nextcloud":
                self.fields["identifiant"].help_text = _(
                    "Identifiant de connexion à Nextcloud (pas l'adresse e-mail, sauf si c'est la même). "
                    "Le PSA crée l'agenda « Planning » et vous le partage.")
            else:
                self.fields["identifiant"].help_text = _("Vide : l'adresse e-mail de votre compte PSA.")
                self.fields["identifiant"].widget.attrs["placeholder"] = self.instance.utilisateur.email \
                    if self.instance.utilisateur_id else ""
        if f is not None:
            self.fields["agenda"].help_text = f.aide_agenda
            self.fields["agenda"].label = _("Adresse de l'agenda") if not f.prepare_seul else _("Agenda")
        self.rangs = [tuple(n for n in ("identifiant", "agenda") if n in self.fields), "actif"]

    def clean_agenda(self):
        agenda = self.cleaned_data.get("agenda", "").strip()
        f = self.fournisseur
        if agenda and f is not None and not f.prepare_seul and f.code == "caldav" \
                and not agenda.startswith(("https://", "http://")) and not getattr(f, "base", ""):
            raise forms.ValidationError(_("Donner l'adresse complète de l'agenda (https://…)."))
        return agenda
