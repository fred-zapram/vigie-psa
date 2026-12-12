from django import template

from aide import rendu

register = template.Library()


@register.inclusion_tag("aide/_bulle.html")
def bulle(texte="", article="", ancre="", libelle=""):
    """Bulle d'aide : un « i » qui déplie une explication, avec un lien vers l'article du centre d'aide."""
    return {"texte": texte, "lien": rendu.url_article(article, ancre) if article else "", "libelle": libelle}


@register.simple_tag
def aide_url(article, ancre=""):
    return rendu.url_article(article, ancre)
