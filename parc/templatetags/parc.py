from django import template

from clients.models import Contrat

from ..models import perimetre_de
from ..services import compteurs

register = template.Library()


def a_un_contrat_msp(client):
    return any(c.en_cours() for c in Contrat.objects.filter(client=client, perimetre__isnull=False))


@register.simple_tag
def perimetre_resume(contrat):
    """Compteurs du contrat MSP, ou None si le contrat n'a pas de périmètre."""
    return compteurs(contrat) if perimetre_de(contrat) else None


@register.filter
def icone_appareil(type_):
    return {"ordinateur": "ordinateur", "mobile": "telephone", "tablette": "ordinateur", "serveur": "ordinateur",
            "reseau": "lieu", "imprimante": "imprimer"}.get(type_, "autre")
