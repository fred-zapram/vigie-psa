"""Gabarit commun des articles de la base de connaissances : le même en-tête sur le portail, dans l'aperçu de
l'équipe et dans le PDF (logo de la société, logo du client, niveau TLP), quel que soit le format du contenu."""
from django.utils import timezone
from django.utils.translation import gettext as _

from clients.models import Client

from .models import Article, CategorieArticle


def niveau_tlp(visibilite):
    """Niveau TLP (Traffic Light Protocol 2.0) déduit de la visibilité : rien à saisir, rien qui se contredise."""
    if visibilite == Article.Visibilite.CLIENTS:
        return {"rang": 1, "code": "green", "nom": "TLP:GREEN",
                "aide": _("Peut circuler entre nos clients, sans publication sur un site ouvert.")}
    if visibilite == Article.Visibilite.CERTAINS:
        return {"rang": 2, "code": "amber", "nom": "TLP:AMBER", "aide": _("Réservé aux entreprises destinataires.")}
    return {"rang": 3, "code": "amber", "nom": "TLP:AMBER+STRICT", "aide": _("Réservé à notre équipe.")}


def niveau_du_recueil(articles):
    """Un document qui réunit plusieurs articles prend le niveau du plus restreint."""
    return max((niveau_tlp(a.visibilite) for a in articles), key=lambda n: n["rang"])


def logo_du_client(visibilite, clients):
    """Logo du destinataire, seulement si l'article est réservé à UN client : jamais celui d'un autre."""
    clients = list(clients)
    if visibilite != Article.Visibilite.CERTAINS or len(clients) != 1:
        return None
    return getattr(clients[0], "logo", None)


def entete(a):
    return {"titre": a.titre, "resume": a.resume, "rubrique": str(a.rubrique) if a.rubrique_id else "",
            "tlp": niveau_tlp(a.visibilite), "logo_client": logo_du_client(a.visibilite, a.clients.all()),
            "modifie_le": a.modifie_le}


def entete_saisie(donnees):
    """En-tête d'un article en cours de saisie (aperçu), à partir des champs du formulaire."""
    def cles(noms):
        return [v for v in noms if v.isdecimal()][:500]

    visibilite = donnees.get("visibilite") or Article.Visibilite.CLIENTS
    rubrique = CategorieArticle.objects.filter(pk__in=cles([donnees.get("rubrique", "")])).first()
    return {"titre": donnees.get("titre", "").strip() or _("Titre de l'article"),
            "resume": donnees.get("resume", "").strip(), "rubrique": str(rubrique or ""), "tlp": niveau_tlp(visibilite),
            "logo_client": logo_du_client(visibilite, Client.objects.filter(pk__in=cles(donnees.getlist("clients")))),
            "modifie_le": timezone.now()}


def modeles():
    """Plans proposés pour un nouvel article, en Markdown."""
    return [
        {"nom": _("Tutoriel pas à pas"), "contenu": _(
            "Ce guide explique comment [but à atteindre]. Durée : environ [5] minutes.\n\n"
            "## Avant de commencer\n\n- [Ce qu'il faut avoir sous la main]\n- [Accès ou droits nécessaires]\n\n"
            "## Étapes\n\n1. Ouvrez [application ou réglage].\n2. Cliquez sur **[nom du bouton]**.\n"
            "3. [Action suivante]\n\n"
            "## Vérifier que tout fonctionne\n\n[Ce que vous devez voir à l'écran]\n\n"
            "## Si cela ne marche pas\n\nÉcrivez-nous depuis le portail en précisant l'étape où vous êtes bloqué.\n")},
        {"nom": _("Dépannage"), "contenu": _(
            "## Ce que vous constatez\n\n[Le symptôme ou le message d'erreur exact]\n\n"
            "## À essayer en premier\n\n1. [Vérification la plus simple]\n2. [Vérification suivante]\n\n"
            "## Pourquoi cela arrive\n\n[La cause, en une ou deux phrases]\n\n"
            "## Toujours bloqué ?\n\nÉcrivez-nous depuis le portail en indiquant :\n\n"
            "- l'appareil concerné ;\n- l'heure du problème ;\n- une capture d'écran du message.\n")},
        {"nom": _("Question-réponse"), "contenu": _(
            "**En bref :** [la réponse en une phrase].\n\n"
            "## En détail\n\n[L'explication, avec un exemple]\n\n"
            "## Questions proches\n\n**[Autre question fréquente ?]**\n\n[Réponse courte]\n")},
    ]
