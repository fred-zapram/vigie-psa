"""Lecture des secrets par le compte de service, à la place de 1Password Connect.

Mêmes fonctions et mêmes résultats que documentation.onepassword (qui délègue ici quand le
connecteur est actif avec « Lire les secrets par le compte de service »). Avantage : le compte
de service voit tout de suite les coffres qu'il crée, sans nouveau jeton ni redéploiement.
"""
from django.utils.translation import gettext as _

from . import sdk


def _champs(item):
    return item.fields or []


def coffre_id(jeton, nom):
    async def chercher(client, op):
        coffres = [(v.id, v.title) for v in await client.vaults.list()]
        for vid, titre in coffres:
            if titre == nom:
                return vid
        if " - " in nom:
            prefixe = nom.split(" - ", 1)[0] + " - "
            for vid, titre in coffres:
                if str(titre).startswith(prefixe):
                    return vid
        return None
    vid = sdk.appeler(jeton, chercher)
    if not vid:
        raise sdk.Erreur1Password(
            _("Coffre 1Password « %(nom)s » introuvable ou non autorisé pour le compte de service.") % {"nom": nom})
    return vid


def elements(jeton, nom_coffre):
    from documentation.onepassword import Element
    vid = coffre_id(jeton, nom_coffre)

    async def lister(client, op):
        return await client.items.list(vid)
    resultat = []
    for e in sdk.appeler(jeton, lister):
        sites = getattr(e, "websites", None) or []
        url = getattr(sites[0], "url", "") if sites else ""
        categorie = getattr(e.category, "value", e.category)
        resultat.append(Element(id=e.id, cle=e.title or "", categorie=str(categorie or "").upper(), url=url or "",
                                coffre_id=vid))
    return resultat


def valeur(jeton, coffre_id_, element_id):
    """Champ mot de passe, sinon premier champ masqué (comme avec Connect)."""
    async def lire(client, op):
        item = await client.items.get(coffre_id_, element_id)
        champs = _champs(item)
        for c in champs:
            if c.id == "password" and c.value:
                return str(c.value)
        for c in champs:
            if getattr(c.field_type, "value", c.field_type) == "Concealed" and c.value:
                return str(c.value)
        return ""
    return sdk.appeler(jeton, lire)


def champs(jeton, nom_coffre, titre):
    """{libellé ou identifiant en minuscules: valeur} d'un élément nommé (identifiants d'API d'un client)."""
    vid = coffre_id(jeton, nom_coffre)

    async def lire(client, op):
        trouve = next((i for i in await client.items.list(vid) if i.title == titre), None)
        if trouve is None:
            return None
        resultat = {}
        for c in _champs(await client.items.get(vid, trouve.id)):
            if c.value in (None, ""):
                continue
            for cle in (c.title, c.id):
                if cle:
                    resultat.setdefault(str(cle).strip().lower(), str(c.value))
        return resultat
    resultat = sdk.appeler(jeton, lire)
    if resultat is None:
        raise sdk.Erreur1Password(_("Élément « %(titre)s » introuvable dans le coffre « %(nom_coffre)s ».")
                                  % {"titre": titre, "nom_coffre": nom_coffre})
    return resultat


def coffres(jeton):
    async def lister(client, op):
        return [(v.id, v.title) for v in await client.vaults.list()]
    return sdk.appeler(jeton, lister)


def titres(jeton, coffre_id_):
    async def lister(client, op):
        return [(i.id, i.title or "") for i in await client.items.list(coffre_id_)]
    return sdk.appeler(jeton, lister)


def champs_element(jeton, coffre_id_, element_id):
    from documentation.onepassword import ChampElement

    async def lire(client, op):
        return [ChampElement(id=str(c.id or ""), libelle=str(c.title or ""), valeur=str(c.value),
                             masque=getattr(c.field_type, "value", c.field_type) == "Concealed")
                for c in _champs(await client.items.get(coffre_id_, element_id)) if c.value not in (None, "")]
    return sdk.appeler(jeton, lire)
