"""Création du coffre 1Password d'un client, et lien coffre ↔ client.

Le lien est un LienExterne(integration="onepassword", genre="coffre") :
- id_externe = identifiant du coffre dans 1Password ;
- « attente:<pk> » tant que le coffre reste à créer (1Password injoignable, droits manquants…),
  repris par la synchronisation « Coffres » et par le bouton de la fiche client.

Avant de créer, on cherche toujours un coffre au nom du client (« <code> - <nom> », ou qui
commence par « <code> - ») : jamais de doublon, même si le lien a été perdu.
"""
import secrets as aleatoire
import string

from django.utils import timezone
from django.utils.translation import gettext as _

from clients.models import Client
from documentation.models import nom_coffre
from integrations.models import LienExterne

from . import nomenclature, sdk

CODE = "onepassword"
GENRE = "coffre"
ATTENTE = "attente:"

# Droits du groupe des techniciens (constantes du SDK, combinées). 1Password Business impose des
# dépendances : modifier suppose voir et révéler, archiver suppose modifier.
DROITS = {
    "lecture": ("READ_ITEMS", "REVEAL_ITEM_PASSWORD"),
    "edition": ("READ_ITEMS", "REVEAL_ITEM_PASSWORD", "UPDATE_ITEM_HISTORY", "CREATE_ITEMS", "UPDATE_ITEMS"),
    "gestion": ("READ_ITEMS", "REVEAL_ITEM_PASSWORD", "UPDATE_ITEM_HISTORY", "CREATE_ITEMS", "UPDATE_ITEMS",
                "ARCHIVE_ITEMS", "DELETE_ITEMS"),
}


def lien(client):
    return LienExterne.objects.filter(integration=CODE, genre=GENRE, client=client).first()


def a_un_coffre(client):
    l = lien(client)
    return bool(l and not l.id_externe.startswith(ATTENTE))


def particulier_exclu(connecteur, client):
    """Particulier sans coffre automatique (réglage) : le bouton de sa fiche reste disponible."""
    return bool(client.est_particulier and connecteur.reglage("sans_particuliers"))


def concerne(connecteur, client):
    """Le client doit-il avoir un coffre ? Il lui faut un code ; prospects et particuliers selon les réglages."""
    if not client.code_client or particulier_exclu(connecteur, client):
        return False
    statuts = {Client.Statut.CLIENT}
    if connecteur.reglage("des_le_prospect"):
        statuts.add(Client.Statut.PROSPECT)
    return client.statut in statuts


def mettre_en_attente(client, motif=""):
    l = lien(client)
    if l is None:
        l = LienExterne(integration=CODE, genre=GENRE, client=client, id_externe=f"{ATTENTE}{client.pk}")
    if l.id_externe.startswith(ATTENTE):
        l.libelle = nom_coffre(client)
        l.donnees = {**(l.donnees or {}), "etat": "attente", "motif": str(motif)[:300]}
        l.save()
    return l


def _mot_de_passe(longueur=32):
    alphabet = string.ascii_letters + string.digits
    return "".join(aleatoire.choice(alphabet) for _ in range(longueur))


def _perms(op, niveau):
    valeur = 0
    for nom in DROITS.get(niveau, DROITS["edition"]):
        valeur |= getattr(op, nom)
    return valeur


def _elements_de_depart(op, coffre_id, client):
    volume = f"{client.code_client}-IDs"
    etiquette = nomenclature.PAR_NOM[nomenclature.DOMAINE_PSA].etiquette
    elements = [op.ItemCreateParams(
        vault_id=coffre_id, category=op.ItemCategory.SECURENOTE, title=nomenclature.TITRE_LISEZ_MOI,
        notes=nomenclature.texte_lisez_moi(client.code_client), tags=[etiquette])]
    for titre in (nomenclature.mot_de_passe_image(volume), nomenclature.mot_de_passe_copie_pdf(volume)):
        elements.append(op.ItemCreateParams(
            vault_id=coffre_id, category=op.ItemCategory.PASSWORD, title=titre, tags=[etiquette],
            fields=[op.ItemField(id="password", title="password", field_type=op.ItemFieldType.CONCEALED,
                                 value=_mot_de_passe())]))
    return elements


def coffres_existants(connecteur):
    """[(id, titre)] des coffres que le compte de service voit."""
    async def lister(client, op):
        return [(v.id, v.title) for v in await client.vaults.list()]
    return sdk.appeler(connecteur.secret("jeton"), lister)


def chercher(existants, client):
    """L'identifiant d'un coffre déjà au nom du client, ou None."""
    nom = nom_coffre(client)
    prefixe = f"{client.code_client} - "
    for vid, titre in existants:
        if titre == nom or titre == client.code_client or str(titre).startswith(prefixe):
            return vid, titre
    return None


def creer(connecteur, client, existants=None):
    """Crée (ou retrouve) le coffre du client et enregistre le lien.

    Rend (lien, créé: bool, avertissements: [str]). Lève sdk.Erreur1Password si le coffre n'a pas
    pu être créé : le lien reste alors « en attente » avec le motif.
    """
    try:
        if existants is None:
            existants = coffres_existants(connecteur)
        trouve = chercher(existants, client)
        if trouve:
            return _enregistrer(client, *trouve, cree=False), False, []

        titre = nom_coffre(client)
        description = _("Client %(code)s, coffre créé par le PSA le %(date)s.") % {
            "code": client.code_client, "date": timezone.localdate().strftime("%d/%m/%Y")}
        groupe = str(connecteur.reglage("groupe_id") or "").strip()
        niveau = connecteur.reglage("droits") or "edition"
        admins = bool(connecteur.reglage("acces_admins"))
        depart = bool(connecteur.reglage("elements_depart"))

        async def creation(c, op):
            coffre = await c.vaults.create(op.VaultCreateParams(
                title=titre, description=description, allow_admins_access=admins))
            avertissements = []
            if groupe:
                try:
                    await c.vaults.grant_group_permissions(
                        coffre.id, [op.GroupAccess(group_id=groupe, permissions=_perms(op, niveau))])
                except Exception as e:  # noqa: BLE001 : le coffre existe, on le dit sans l'effacer
                    avertissements.append(_("Accès du groupe non donné : %(m)s") % {"m": sdk.traduire(e)})
            if depart:
                for params in _elements_de_depart(op, coffre.id, client):
                    try:
                        await c.items.create(params)
                    except Exception as e:  # noqa: BLE001
                        avertissements.append(_("« %(t)s » non créé : %(m)s") % {"t": params.title, "m": sdk.traduire(e)})
            return coffre.id, avertissements

        coffre_id, avertissements = sdk.appeler(connecteur.secret("jeton"), creation)
    except sdk.Erreur1Password as e:
        mettre_en_attente(client, e)
        raise
    l = _enregistrer(client, coffre_id, titre, cree=True, avertissements=avertissements)
    return l, True, avertissements


def _enregistrer(client, coffre_id, titre, cree, avertissements=()):
    l = lien(client) or LienExterne(integration=CODE, genre=GENRE, client=client)
    l.id_externe = coffre_id
    l.libelle = titre
    l.vu_le = timezone.now()
    l.donnees = {"etat": "cree" if cree else "retrouve", "le": timezone.now().isoformat(),
                 "avertissements": [str(a) for a in avertissements]}
    l.save()
    return l
