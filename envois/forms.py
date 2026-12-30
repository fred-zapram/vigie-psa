from email.utils import parseaddr

from django import forms
from django.contrib.auth.models import User
from django.core.validators import validate_email

from espace.forms import Disposition

from . import boites
from .models import BoiteEnvoi
from .services import adresses, expediteur
from django.utils.translation import gettext as _, gettext_lazy


def _verifier(texte, obligatoire):
    liste = adresses(texte)
    if obligatoire and not liste:
        raise forms.ValidationError(_("Indiquer au moins une adresse."))
    for a in liste:
        try:
            validate_email(a)
        except forms.ValidationError:
            raise forms.ValidationError((_("Adresse illisible : %(a)s") % {"a": a}))
    return ", ".join(liste)


class EnvoiForm(Disposition, forms.Form):
    """`user` : ses boîtes remplissent « De ». Le choix est revérifié à chaque envoi."""
    de = forms.ChoiceField(label=gettext_lazy("de"), help_text=gettext_lazy("Les réponses du client arrivent dans cette boîte."))
    a = forms.CharField(label=gettext_lazy("à"), help_text=gettext_lazy("Plusieurs adresses : les séparer par des virgules."))
    copie = forms.CharField(label=gettext_lazy("copie"), required=False)
    objet = forms.CharField(max_length=200)
    message = forms.CharField(widget=forms.Textarea(attrs={"rows": 12}))

    rangs = ["de", ("a", "copie"), "objet", "message"]

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.boites = boites.disponibles(user)
        self.defaut = boites.par_defaut(user, self.boites)
        champ = self.fields["de"]
        champ.choices = [(b.cle, f"{b.adresse} ({parseaddr(expediteur(user, b))[0]})") for b in self.boites]
        champ.initial = self.defaut.cle if self.defaut else None
        # crm.js : l'adresse de la signature suit la boîte choisie.
        champ.widget.attrs["data-boite-envoi"] = "id_message"

    def clean_de(self):
        """La Boite elle-même : ChoiceField a déjà refusé une clé hors de la liste de cette personne."""
        return next(b for b in self.boites if b.cle == self.cleaned_data["de"])

    def clean_a(self):
        return _verifier(self.cleaned_data["a"], True)

    def clean_copie(self):
        return _verifier(self.cleaned_data["copie"], False)


class EnvoiDevisForm(EnvoiForm):
    annexes = forms.BooleanField(label=gettext_lazy("joindre les annexes PDF (proposition commerciale, pièces du devis)"),
                                 required=False, initial=True)

    rangs = ["de", ("a", "copie"), "objet", "message", "annexes"]


class _Boite(Disposition, forms.ModelForm):
    mot_de_passe = forms.CharField(
        label=gettext_lazy("mot de passe d'application"), required=False, max_length=500, strip=False,
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password", "spellcheck": "false"}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["nom"].help_text = _("Ce que lit le client. Vide : votre prénom, votre nom et la société.")
        if self.instance.mot_de_passe_chiffre:
            self.fields["mot_de_passe"].widget.attrs["placeholder"] = "••••••••"

    def clean_adresse(self):
        return self.cleaned_data["adresse"].strip().lower()

    def _doublon(self, adresse, proprietaire):
        if BoiteEnvoi.objects.filter(adresse=adresse, proprietaire=proprietaire).exclude(pk=self.instance.pk).exists():
            self.add_error("adresse", _("Cette boîte est déjà enregistrée."))

    def _controler(self, utilisateur, mot_de_passe):
        """Essaie le compte auprès du serveur, sauf si rien n'a changé."""
        if self.errors or not {"adresse", "identifiant", "mot_de_passe"} & set(self.changed_data):
            return
        try:
            boites.verifier(self.user, utilisateur, mot_de_passe)
        except forms.ValidationError as e:
            self.add_error("mot_de_passe", e)

    def save(self, commit=True):
        if self.cleaned_data.get("mot_de_passe"):
            self.instance.mot_de_passe = self.cleaned_data["mot_de_passe"]
        return super().save(commit)


class BoitePersonnelleForm(_Boite):
    class Meta:
        model = BoiteEnvoi
        fields = ["adresse", "nom"]

    rangs = ["adresse", "mot_de_passe", "nom"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mot_de_passe"].help_text = _(
            "À créer chez votre hébergeur de messagerie, pour Vigie PSA seulement. Rangé chiffré, jamais réaffiché.")
        self.fields["mot_de_passe"].required = not self.instance.mot_de_passe  # vide : garde celui en place

    def clean(self):
        d = super().clean()
        self._doublon(d.get("adresse"), self.user)
        mot_de_passe = d.get("mot_de_passe") or self.instance.mot_de_passe
        self._controler(d.get("adresse"), mot_de_passe)
        return d

    def save(self, commit=True):
        self.instance.proprietaire = self.user
        return super().save(commit)


class BoitePartageeForm(_Boite):
    class Meta:
        model = BoiteEnvoi
        fields = ["adresse", "nom", "identifiant", "personnes"]
        widgets = {"personnes": forms.CheckboxSelectMultiple}

    effacer = forms.BooleanField(label=gettext_lazy("Effacer le mot de passe et envoyer avec le compte du serveur"),
                                 required=False)

    sections = [(None, ["adresse", "nom"]), (gettext_lazy("Connexion"), ["mot_de_passe", "identifiant", "effacer"]),
                (gettext_lazy("Droits d'envoi"), ["personnes"])]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["nom"].help_text = _("Ce que lit le client, par exemple « Service commercial ». Vide : le prénom et le "
                                         "nom de la personne qui écrit, et la société.")
        self.fields["mot_de_passe"].help_text = _(
            "Rangé chiffré, jamais réaffiché. Vide : le mail part avec le compte du serveur, chez qui cette adresse "
            "doit être déclarée comme alias.")
        self.fields["identifiant"].help_text = _("Seulement s'il diffère de l'adresse, pour un alias par exemple.")
        personnes = self.fields["personnes"]
        personnes.queryset = User.objects.filter(is_active=True, is_staff=True).order_by("first_name", "last_name", "username")
        personnes.label_from_instance = lambda u: u.get_full_name() or u.username
        personnes.help_text = _("Elles seules peuvent écrire depuis cette adresse. Il leur faut aussi le module Commerce.")
        personnes.required = True
        if not self.instance.mot_de_passe_chiffre:
            del self.fields["effacer"]
            self.sections = [(t, [r for r in rangs if r != "effacer"]) for t, rangs in self.sections]

    def clean(self):
        d = super().clean()
        self._doublon(d.get("adresse"), None)
        if d.get("effacer"):
            if d.get("mot_de_passe"):
                self.add_error("effacer", _("Saisir un mot de passe ou l'effacer, pas les deux."))
            return d
        mot_de_passe = d.get("mot_de_passe") or self.instance.mot_de_passe
        if mot_de_passe:
            self._controler(d.get("identifiant") or d.get("adresse"), mot_de_passe)
        elif d.get("identifiant"):
            self.add_error("mot_de_passe", _("Indiquer le mot de passe de ce compte, ou laisser le compte vide."))
        return d

    def save(self, commit=True):
        if self.cleaned_data.get("effacer"):
            self.instance.mot_de_passe = ""
        return super().save(commit)
