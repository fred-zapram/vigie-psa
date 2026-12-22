"""Champ de formulaire « recherche avec suggestions » : clients, contacts, articles, affaires.

Il remplace une liste déroulante devenue trop longue : la page ne porte que le choix actuel, et le
navigateur demande les suggestions à /suggestions/<genre>/ (espace/suggestions.py) pendant la frappe.
La valeur envoyée reste l'identifiant, contrôlé par le ModelChoiceField comme avant. Script : crm.js
(« data-recherche »).
"""
from django import forms
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _


class ChampRecherche(forms.Widget):
    """Recherche avec suggestions à la place d'une liste déroulante.

    `depend` : nom du champ (du même formulaire) qui limite la recherche, ex. le client d'un contact."""

    TEXTES = {"clients": lambda o: o.nom, "contacts": str, "affaires": lambda o: o.intitule,
              "articles": lambda o: o.libelle}

    def __init__(self, genre, queryset, depend="", parametres="", placeholder="", attrs=None):
        super().__init__(attrs)
        self.genre, self.queryset, self.depend = genre, queryset, depend
        self.parametres, self.placeholder = parametres, placeholder

    def render(self, name, value, attrs=None, renderer=None):
        attrs = {**self.attrs, **(attrs or {})}
        valeur = getattr(value, "pk", value)
        objet = self.queryset.filter(pk=valeur).first() if str(valeur or "").isdigit() else None
        prefixe = name[:name.rfind("-") + 1]  # « lignes-0- » dans un formulaire à lignes
        return render_to_string("espace/_recherche.html", {
            "nom": name, "valeur": objet.pk if objet else "", "texte": self.TEXTES[self.genre](objet) if objet else "",
            "id": attrs.pop("id", None) or f"id_{name}", "requis": attrs.pop("required", False),
            "attrs": {k: v for k, v in attrs.items() if k != "class"},
            "url": reverse("suggestions", args=[self.genre]) + (f"?{self.parametres}" if self.parametres else ""),
            "depend": f"{prefixe}{self.depend}" if self.depend else "", "champ_depend": self.depend,
            "placeholder": self.placeholder or _("Rechercher…")})


def rechercher(form, nom, genre, **options):
    """Passe le champ `nom` du formulaire en recherche avec suggestions."""
    champ = form.fields[nom]
    champ.widget = ChampRecherche(genre, champ.queryset, **options)
    champ.widget.is_required = champ.required
