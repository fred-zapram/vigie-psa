from django.utils import translation

from .catalogue import LANGUES, langue


def langues(request):
    """Le sélecteur de langue : la langue active et celles proposées."""
    active = langue(translation.get_language())
    return {"langue_active": active, "langues_proposees": LANGUES, "textes_js": textes_js}


def textes_js():
    """Textes affichés par les scripts (static/zapram/*.js), traduits côté serveur et posés dans la
    page par json_script : les scripts les lisent avec psaTexte("texte français")."""
    from django.utils.translation import gettext as _, gettext_noop
    sources = [
        gettext_noop("Recherche…"),
        gettext_noop("Aucune entreprise trouvée. Saisie manuelle ci-dessous."),
        gettext_noop("Cessée"),
        gettext_noop("Déjà dans le CRM"),
        gettext_noop("L'annuaire ne répond pas. Saisie manuelle possible."),
        gettext_noop("Fiche préremplie avec %(nom)s."),
        gettext_noop("Fiche préremplie avec %(nom)s (dirigeant : %(dirigeant)s)."),
        gettext_noop("Vérifier puis enregistrer."),
        gettext_noop("replié"),
        gettext_noop("déplié"),
        gettext_noop("Clé du secret (titre de l'élément dans 1Password) :"),
        gettext_noop("Lecture impossible"),
        gettext_noop("Envoi de l'image…"),
        gettext_noop("Image insérée. Enregistrez pour la voir dans l'aperçu."),
        gettext_noop("Envoi impossible."),
        gettext_noop("Copie impossible"),
        gettext_noop("copié"),
        gettext_noop("copier"),
        gettext_noop("Lettres, chiffres, _ . - uniquement."),
        gettext_noop("En stock"),
        gettext_noop("Aucun résultat."),
        gettext_noop("Choisir d'abord le client."),
        gettext_noop("Recherche impossible. Réessayer dans un instant."),
        gettext_noop("Ligne libre : « %(texte)s »"),
        gettext_noop("Unités entières seulement."),
        gettext_noop("Modification impossible. Rechargez la page."),
        gettext_noop("Disposition enregistrée."),
        gettext_noop("Disposition non enregistrée. Vérifiez la connexion puis recommencez."),
    ]
    return {texte: _(texte) for texte in sources}
