"""Dépôt automatique des devis, bons de commande et factures dans le dossier du client.

    Devis/Devis P2027-001 v1.pdf                    dès qu'il est envoyé ou accepté, une seule fois
    Bons de commande/Bon de commande BC2027-001.pdf dès qu'il est confirmé, remplacé s'il change ensuite
    Factures/Facture <numéro>.pdf                   PDF de Pennylane, facture ou avoir numéroté

Appelé par la tâche clients_dossiers. Suspects et prospects n'ont pas de dossier : leurs devis suivent
quand ils deviennent clients. Un document illisible attend une heure et ne bloque pas les autres ; une
panne du serveur de fichiers remonte (OSError), tout reste à déposer au passage suivant.
"""
import hashlib
import logging
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext as _

import fichiers
from clients.models import Client
from commandes.models import BonCommande
from commercial.models import Proposition
from langues.services import en_langue_documents

from .models import DepotDocument

log = logging.getLogger(__name__)

PAR_PASSAGE = 10                 # par genre : la tâche passe chaque minute
NOUVEL_ESSAI = timedelta(hours=1)
# Première synchro d'un compte Pennylane déjà rempli : ne pas rapatrier des années de factures.
FACTURES_RECENTES = timedelta(days=31)
SANS_DOSSIER = (Client.Statut.SUSPECT, Client.Statut.PROSPECT)
Genre = DepotDocument.Genre


def _a_faire(requete, genre, cle="pk"):
    """Retire les documents déposés, antérieurs, ou dont le dernier essai raté est récent."""
    return requete.exclude(Exists(DepotDocument.objects.filter(genre=genre, objet_id=OuterRef(cle)).filter(
        Q(anterieur=True) | ~Q(chemin="") | Q(essaye_le__gt=timezone.now() - NOUVEL_ESSAI))))


def _deposer(genre, objet_id, client, dossier, nom, produire, empreinte=""):
    """Range un PDF. False s'il n'a pas pu être produit."""
    try:
        octets = produire()
    except Exception:  # noqa: BLE001 : mise en page ou Pennylane, les autres documents continuent
        log.exception("Dépôt de « %s » : PDF indisponible", nom)
        # Le chemin d'un ancien dépôt est gardé, l'essai compte quand même.
        DepotDocument.objects.update_or_create(genre=genre, objet_id=objet_id)
        return False
    chemin = f"{client.dossier_nextcloud.rstrip('/')}/{dossier}/{nom.replace('/', '-')}"
    fichiers.stockage().remplacer(chemin, ContentFile(octets))
    DepotDocument.objects.update_or_create(genre=genre, objet_id=objet_id, defaults={
        "chemin": chemin, "empreinte": empreinte, "anterieur": False})
    return True


def _devis(limite):
    from commercial.pdf import pdf_devis
    requete = _a_faire(Proposition.objects.filter(
        statut__in=[Proposition.Statut.ENVOYEE, Proposition.Statut.ACCEPTEE]).exclude(
        opportunite__client__statut__in=SANS_DOSSIER), Genre.DEVIS)
    return sum(_deposer(
        Genre.DEVIS, p.pk, p.opportunite.client, "Devis",
        _("Devis %(numero)s v%(version)s.pdf") % {"numero": p.numero, "version": p.version},
        lambda p=p: pdf_devis(p))
        for p in requete.select_related("opportunite__client", "opportunite__contact").order_by("-pk")[:limite])


def _empreinte(bc):
    """Ce que le PDF montre et qui peut changer après confirmation."""
    vu = [bc.objet, bc.contact_id, bc.confirme_le, bc.signe_le, bc.signataire] + [
        (l.libelle, l.description, l.quantite, l.prix_unitaire, l.remise, l.recurrent, l.quantite_realisee)
        for l in bc.lignes.all()]
    return hashlib.sha256(repr(vu).encode()).hexdigest()


def _bons(limite):
    from commandes.pdf import pdf_bon
    S = BonCommande.Statut
    bons = BonCommande.objects.filter(statut__in=[S.CONFIRME, S.EN_COURS, S.TERMINE]).exclude(
        client__statut__in=SANS_DOSSIER).select_related("client", "proposition", "contact").prefetch_related("lignes")
    deposes = DepotDocument.objects.filter(genre=Genre.BON, objet_id=OuterRef("pk")).exclude(chemin="")
    # Un bon terminé a pu changer juste avant : comparé tant qu'il a été modifié après son dépôt.
    suivis = bons.filter(Exists(deposes)).filter(
        ~Q(statut=S.TERMINE) | Exists(deposes.filter(essaye_le__lt=OuterRef("modifie_le"))))
    empreintes = dict(DepotDocument.objects.filter(genre=Genre.BON).values_list("objet_id", "empreinte"))
    a_faire = [(bc, _empreinte(bc)) for bc in _a_faire(bons, Genre.BON).order_by("-pk")[:limite]]
    a_faire += [(bc, e) for bc in suivis for e in [_empreinte(bc)] if empreintes[bc.pk] != e][:limite]
    return sum(_deposer(
        Genre.BON, bc.pk, bc.client, "Bons de commande",
        _("Bon de commande %(numero)s.pdf") % {"numero": bc.numero}, lambda bc=bc: pdf_bon(bc), empreinte)
        for bc, empreinte in a_faire)


def _pdf_pennylane(api, document):
    from integrations_pennylane.services import lien_pdf

    from .services import _telecharger
    octets = _telecharger(lien_pdf(api, document))
    if not octets.startswith(b"%PDF"):
        raise ValueError("Pennylane n'a pas renvoyé un PDF")
    return octets


def _factures(limite, toutes):
    from integrations.registre import actif
    from integrations_pennylane.models import Document
    connecteur = actif("pennylane")
    if connecteur is None:
        return 0
    requete = Document.objects.filter(genre=Document.Genre.FACTURE, brouillon=False, client__isnull=False).exclude(
        numero="").exclude(statut__in=["draft", "proforma", "incomplete"]).exclude(client__statut__in=SANS_DOSSIER)
    if not toutes:
        requete = requete.filter(date__gte=timezone.localdate() - FACTURES_RECENTES)
    documents = list(_a_faire(requete, Genre.FACTURE, "pennylane_id").select_related("client").order_by("-pk")[:limite])
    if not documents:
        return 0
    api, nombre, rates = connecteur.api(), 0, 0
    for d in documents:
        avoir = d.statut == "credit_note" or (d.montant_ttc or 0) < 0
        nom = (_("Avoir %(numero)s.pdf") if avoir else _("Facture %(numero)s.pdf")) % {"numero": d.numero}
        if _deposer(Genre.FACTURE, d.pennylane_id, d.client, "Factures", nom, lambda d=d: _pdf_pennylane(api, d)):
            nombre += 1
        else:
            rates += 1
            if rates == 3:  # Pennylane ne répond sans doute plus : ne pas retenir les autres tâches
                break
    return nombre


@en_langue_documents
def deposer_les_documents(existants=False):
    """Range les documents en attente et renvoie leur nombre.

    existants : aussi ceux d'avant cette fonction et les factures anciennes, sans limite de nombre."""
    if not fichiers.distant():
        return 0
    if existants:
        DepotDocument.objects.filter(anterieur=True).delete()
    limite = None if existants else PAR_PASSAGE
    return _devis(limite) + _bons(limite) + _factures(limite, existants)
