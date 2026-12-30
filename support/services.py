"""Opérations du support, partagées par l'écran de travail, le portail et la relève des mails."""
import mimetypes

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from integrations import evenements

from . import notifications
from .models import (Message, Niveau, NotePrivee, PieceJointe, RegleAutomatique, SaisieTemps, Ticket,
                     TicketRecurrent, VersionNotePrivee, entete_note)
from django.utils.translation import gettext as _

TAILLE_MAX_PJ = 20 * 1024 * 1024


def appliquer_regles(ticket):
    for regle in RegleAutomatique.objects.filter(actif=True):
        if regle.correspond(ticket):
            regle.appliquer(ticket)


def joindre(message, fichiers):
    """fichiers : objets UploadedFile ou tuples (nom, octets, type_mime)."""
    for f in fichiers:
        if isinstance(f, tuple):
            nom, contenu, type_mime = f
            f = ContentFile(contenu, name=nom)
        else:
            nom, type_mime = f.name, getattr(f, "content_type", "")
        if f.size > TAILLE_MAX_PJ:
            continue
        pj = PieceJointe(message=message, nom=nom[:255], taille=f.size,
                         type_mime=type_mime or mimetypes.guess_type(nom)[0] or "")
        pj.fichier.save(nom, f, save=False)
        pj.save()


CANAUX_A_QUALIFIER = (Ticket.Canal.PORTAIL, Ticket.Canal.MAIL)


@transaction.atomic
def creer_ticket(*, sujet, description="", client=None, demandeur=None, demandeur_email="",
                 canal=Ticket.Canal.TELEPHONE, auteur=None, fichiers=(), message_id="", notifier=True,
                 a_qualifier=None, **champs):
    if a_qualifier is None:
        # Déposé par le client lui-même : personne de l'équipe n'a encore vérifié le classement.
        a_qualifier = canal in CANAUX_A_QUALIFIER
    ticket = Ticket(sujet=sujet[:200], description=description, client=client, demandeur=demandeur,
                    demandeur_email=demandeur_email, canal=canal, a_qualifier=a_qualifier, **champs)
    if client and not ticket.site_id:
        ticket.site = client.sites.first()
    appliquer_regles(ticket)
    ticket.save()
    premier = Message.objects.create(
        ticket=ticket, type=Message.Type.CLIENT if canal in (Ticket.Canal.MAIL, Ticket.Canal.PORTAIL)
        else Message.Type.NOTE, texte=description or sujet, auteur=auteur, auteur_contact=demandeur,
        auteur_email=demandeur_email or (demandeur.email if demandeur else ""), message_id=message_id)
    joindre(premier, fichiers)
    if notifier:
        transaction.on_commit(lambda: _notifier_creation(ticket.pk))
    transaction.on_commit(lambda: evenements.publier("ticket_cree", ticket=ticket))
    return ticket


def _notifier_creation(pk):
    ticket = Ticket.objects.get(pk=pk)
    if ticket.canal in (Ticket.Canal.MAIL, Ticket.Canal.PORTAIL):
        mid = notifications.accuse_reception(ticket)
        if mid and not ticket.messages.exclude(message_id="").exists():
            ticket.messages.filter(pk=ticket.messages.first().pk).update(message_id=mid)
        notifications.nouveau_ticket_equipe(ticket)


@transaction.atomic
def repondre(ticket, *, texte, auteur, interne=False, statut=None, fichiers=(), temps_min=0,
             mode=SaisieTemps.Mode.DISTANCE, maintenant=None):
    """Réponse au client (envoyée par mail) ou note interne, avec changement de statut et temps passé."""
    maintenant = maintenant or timezone.now()
    if not (texte or "").strip() and not fichiers:
        # Rien à écrire : seulement le statut et le temps (ex. « Résolu » en arrêtant le chrono).
        message, interne = None, True
    elif interne:
        # Une seule note privée par ticket : le texte s'y ajoute en entrée datée et signée.
        # Les fichiers joints, eux, restent dans le fil (une note privée n'a pas de pièces jointes).
        message = None
        if (texte or "").strip():
            ajouter_a_note_privee(ticket, texte, auteur, maintenant=maintenant)
        if fichiers:
            message = Message.objects.create(ticket=ticket, type=Message.Type.NOTE, auteur=auteur, cree_le=maintenant,
                                             texte=_("Fichiers joints à la note privée"))
            joindre(message, fichiers)
    else:
        message = Message.objects.create(ticket=ticket, type=Message.Type.REPONSE,
                                         texte=texte, auteur=auteur, cree_le=maintenant)
        joindre(message, fichiers)
    if not interne and not ticket.premiere_reponse_le:
        ticket.premiere_reponse_le = maintenant
    if not ticket.assigne_id:
        ticket.assigne = auteur
    elif auteur and auteur.pk != ticket.assigne_id:
        # Un collègue qui répond rejoint le ticket : il sera prévenu de la suite.
        ticket.intervenants.add(auteur)
    if statut:
        ticket.statut = statut
    elif ticket.statut == Ticket.Statut.NOUVEAU:
        ticket.statut = Ticket.Statut.OUVERT
    devient_resolu = ticket.statut == Ticket.Statut.RESOLU and ticket._statut_initial != Ticket.Statut.RESOLU
    ticket.save()
    if temps_min:
        SaisieTemps.objects.create(ticket=ticket, intervenant=auteur, duree_reelle_min=temps_min, mode=mode,
                                   description=(texte or "")[:300])
    if not interne:
        def envoyer():
            mid = notifications.reponse(message)
            if mid:
                Message.objects.filter(pk=message.pk).update(message_id=mid)
        transaction.on_commit(envoyer)
    if devient_resolu:
        transaction.on_commit(lambda: notifications.resolution(ticket))
    return message


@transaction.atomic
def message_client(ticket, *, texte, contact=None, email="", fichiers=(), message_id="", notifier=True):
    """Message du client (portail ou mail) : rouvre le ticket s'il attendait ou était résolu."""
    message = Message.objects.create(ticket=ticket, type=Message.Type.CLIENT, texte=texte, auteur_contact=contact,
                                     auteur_email=email or (contact.email if contact else ""),
                                     message_id=message_id)
    joindre(message, fichiers)
    if ticket.statut in (Ticket.Statut.ATTENTE_CLIENT, Ticket.Statut.RESOLU, Ticket.Statut.ATTENTE_TIERS):
        ticket.statut = Ticket.Statut.OUVERT
        ticket.save()
    elif ticket.statut == Ticket.Statut.FERME:
        # Un ticket fermé ne se rouvre pas : on en ouvre un nouveau, lié.
        nouveau = creer_ticket(sujet=ticket.sujet, description=texte, client=ticket.client,
                               demandeur=ticket.demandeur, demandeur_email=ticket.demandeur_email,
                               canal=ticket.canal, categorie=ticket.categorie, notifier=notifier,
                               a_qualifier=not ticket.client_id)
        nouveau.lie_a.add(ticket)
        message.ticket = nouveau
        message.save(update_fields=["ticket"])
        Message.objects.filter(ticket=nouveau).exclude(pk=message.pk).delete()
        return message
    else:
        ticket.save(update_fields=["modifie_le"])
    if notifier:
        transaction.on_commit(lambda: notifications.message_client_equipe(message))
    return message


class NoteModifiee(Exception):
    """Un collègue a enregistré la note privée depuis qu'on l'a ouverte."""

    def __init__(self, note):
        super().__init__(note.texte)
        self.note = note


def note_privee(ticket):
    """La note privée du ticket, ou None si personne n'en a encore écrit."""
    try:
        return ticket.note_privee
    except NotePrivee.DoesNotExist:
        return None


@transaction.atomic
def enregistrer_note_privee(ticket, texte, auteur, *, version_lue=None, maintenant=None):
    """Remplace le texte de la note privée et garde la version.

    `version_lue` : version d'après laquelle le texte a été écrit (0 : note encore vide). Si un collègue a
    enregistré entre-temps, rien n'est écrasé : NoteModifiee porte la note à jour."""
    maintenant = maintenant or timezone.now()
    texte = (texte or "").replace("\r\n", "\n").rstrip()
    note, _cree = NotePrivee.objects.select_for_update().get_or_create(ticket=ticket)
    derniere = note.versions.values_list("pk", flat=True).first() or 0
    if version_lue is not None and int(version_lue) != derniere:
        raise NoteModifiee(note)
    if texte == note.texte and derniere:
        return note
    note.texte, note.modifie_le, note.modifie_par = texte, maintenant, auteur
    note.save()
    VersionNotePrivee.objects.create(note=note, texte=texte, auteur=auteur, cree_le=maintenant)
    return note


def ajouter_a_note_privee(ticket, texte, auteur, *, maintenant=None):
    """Ajoute à la fin de la note privée une entrée « ▸ date · auteur » suivie du texte."""
    maintenant = maintenant or timezone.now()
    entree = f"{entete_note(auteur, maintenant)}\n{(texte or '').strip()}"
    note = note_privee(ticket)
    actuel = note.texte.rstrip() if note else ""
    return enregistrer_note_privee(ticket, f"{actuel}\n\n{entree}" if actuel else entree, auteur,
                                   maintenant=maintenant)


def evenement(ticket, texte, auteur=None):
    return Message.objects.create(ticket=ticket, type=Message.Type.SYSTEME, texte=texte, auteur=auteur)


@transaction.atomic
def fusionner(principal, doublons, auteur=None):
    """Regroupe les doublons dans le ticket principal (le plus ancien en général)."""
    for t in doublons:
        if t.pk == principal.pk:
            continue
        t.messages.update(ticket=principal)
        t.saisies_temps.update(ticket=principal)
        evenement(principal, (_("%(reference)s « %(sujet)s » fusionné dans ce ticket.") % {"reference": t.reference, "sujet": t.sujet}), auteur)
        t.fusionne_dans = principal
        t.statut = Ticket.Statut.FERME
        t.save()
        evenement(t, (_("Fusionné dans %(reference)s.") % {"reference": principal.reference}), auteur)


@transaction.atomic
def assigner(ticket, utilisateur, auteur=None):
    """Change le responsable ; l'ancien reste sur le ticket comme intervenant."""
    precedent = ticket.assigne
    if (precedent.pk if precedent else None) == (utilisateur.pk if utilisateur else None):
        return ticket
    ticket.assigne = utilisateur
    ticket.save()
    if precedent:
        ticket.intervenants.add(precedent)
    if utilisateur:
        ticket.intervenants.remove(utilisateur)
    if precedent:
        texte = _("Assigné à %(nom)s (au lieu de %(nom2)s).") % {"nom": nom(utilisateur), "nom2": nom(precedent)}
    else:
        texte = _("Assigné à %(nom)s.") % {"nom": nom(utilisateur)}
    evenement(ticket, texte, auteur)
    return ticket


@transaction.atomic
def qualifier(ticket, *, client, demandeur, type, categorie, priorite, assigne, auteur=None):
    """Classement confirmé par l'équipe : le bandeau « À qualifier » disparaît.

    Un demandeur qui n'était pas encore rattaché au client choisi l'est désormais.
    """
    client_change = client.pk != ticket.client_id
    ticket.client, ticket.demandeur, ticket.type = client, demandeur, type
    ticket.categorie, ticket.priorite = categorie, priorite
    if client_change:
        ticket.site = client.sites.first()
        ticket.calculer_sla()  # le type de client (particulier, PME…) peut changer la politique SLA
    if demandeur and not demandeur.clients.filter(pk=client.pk).exists():
        demandeur.clients.add(client)
        evenement(ticket, _("%(contact)s rattaché au client %(client)s.") % {"contact": demandeur, "client": client.nom},
                  auteur)
    ticket.a_qualifier = False
    ticket.qualifie_le = timezone.now()
    ticket.qualifie_par = auteur
    ticket.save()
    assigner(ticket, assigne, auteur=auteur)
    evenement(ticket, _("Ticket qualifié : %(client)s · %(type)s · %(categorie)s · priorité %(priorite)s.") % {
        "client": client.nom, "type": ticket.get_type_display(), "categorie": categorie or _("sans catégorie"),
        "priorite": ticket.get_priorite_display().lower()}, auteur)
    return ticket


@transaction.atomic
def escalader(ticket, *, vers, motif, auteur=None):
    """Passe le ticket au niveau 2 : `vers` en devient responsable, l'ancien assigné reste intervenant."""
    precedent = ticket.assigne
    ticket.niveau = Niveau.N2
    ticket.escalade_le = timezone.now()
    ticket.assigne = vers
    if ticket.statut == Ticket.Statut.NOUVEAU:
        ticket.statut = Ticket.Statut.OUVERT
    ticket.save()
    if precedent and precedent.pk != vers.pk:
        ticket.intervenants.add(precedent)
    ticket.intervenants.remove(vers)
    Message.objects.create(ticket=ticket, type=Message.Type.NOTE, auteur=auteur,
                           texte=f"Escalade au niveau 2 vers {nom(vers)} : {motif}")
    evenement(ticket, (_("Escaladé au niveau 2, assigné à %(nom)s.") % {"nom": nom(vers)}), auteur)
    if not auteur or auteur.pk != vers.pk:
        transaction.on_commit(lambda: notifications.escalade(ticket, motif, auteur))
    transaction.on_commit(lambda: evenements.publier("ticket_escalade", ticket=ticket, motif=motif, auteur=auteur))
    return ticket


@transaction.atomic
def rendre_niveau_1(ticket, *, vers=None, auteur=None):
    """Retour au niveau 1, par exemple pour le suivi une fois le problème compris."""
    ticket.niveau = Niveau.N1
    if vers and vers.pk != ticket.assigne_id:
        if ticket.assigne_id:
            ticket.intervenants.add(ticket.assigne)
        ticket.assigne = vers
        ticket.intervenants.remove(vers)
    ticket.save()
    evenement(ticket, _("Rendu au niveau 1") + ((_(", assigné à %(nom)s.") % {"nom": nom(vers)}) if vers else "."), auteur)
    return ticket


def nom(utilisateur):
    return (utilisateur.get_full_name() or utilisateur.get_username()) if utilisateur else "personne"


MESSAGE_PASSAGE_COMMERCIAL = (
    "Bonjour,\n\n"
    "Votre demande « {sujet} » ne relève pas du support : elle demande une étude et un chiffrage. "
    "Elle est transmise à {commercial}, qui vous recontactera pour préciser votre besoin et vous "
    "proposer une solution.\n\n"
    "Ce ticket est donc clos ; la suite se fera avec votre interlocuteur commercial.")


@transaction.atomic
def confier_au_commercial(ticket, *, note="", auteur=None):
    """Demande de changement hors contrat : affaire dans le pipeline, puis ticket fermé.

    L'affaire est confiée au commercial du client (fiche client) ; sans commercial, elle
    attend dans le pipeline qu'on en choisisse un sur sa fiche. Elle arrive à la première
    étape en cours avec un appel à passer. Le client reçoit un message et le ticket est fermé :
    la qualification se fait dans le pipeline.
    """
    from commercial.models import Activite, Etape, Opportunite
    if not ticket.client_id:
        raise ValueError(_("Choisissez d'abord le client du ticket."))
    if ticket.affaire_id:
        return ticket.affaire
    commercial = ticket.client.responsable
    lignes = [(_("Demande de changement %(reference)s : %(sujet)s") % {"reference": ticket.reference, "sujet": ticket.sujet})]
    if ticket.description:
        lignes.append(ticket.description)
    if note:
        lignes.append((_("Note du support : %(note)s") % {"note": note}))
    affaire = Opportunite.objects.create(
        client=ticket.client, intitule=ticket.sujet[:200], contact=ticket.demandeur, responsable=commercial,
        etape=Etape.objects.filter(nature=Etape.Nature.EN_COURS).order_by("ordre").first(),
        notes="\n\n".join(lignes))
    qui = str(ticket.demandeur) if ticket.demandeur else (ticket.demandeur_email or ticket.client.nom)
    Activite.objects.create(type=Activite.Type.APPEL, objet=f"Rappeler {qui} : {ticket.sujet}"[:200],
                            opportunite=affaire, responsable=commercial)
    ticket.affaire = affaire
    ticket.save()
    evenement(ticket, _("Affaire ouverte dans le pipeline, ")
              + ((_("confiée à %(nom)s.") % {"nom": nom(commercial)}) if commercial else _("commercial à choisir sur l'affaire.")), auteur)
    texte = MESSAGE_PASSAGE_COMMERCIAL.format(
        sujet=ticket.sujet, commercial=(commercial.get_full_name() or _("notre service commercial"))
        if commercial else _("notre service commercial"))
    repondre(ticket, texte=texte, auteur=auteur, statut=Ticket.Statut.FERME)
    if commercial and (not auteur or auteur.pk != commercial.pk):
        transaction.on_commit(lambda: notifications.affaire_commercial(ticket, affaire, auteur))
    return affaire

@transaction.atomic
def ouvrir_ticket_recurrent(pk, jour=None):
    """Ouvre le ticket du jour et programme le suivant. Si le précédent est encore ouvert, il n'est pas doublé :
    une ligne y est ajoutée. Un arrêt prolongé du serveur ne donne qu'un ticket, pas un par date manquée.

    Renvoie le ticket créé, ou None."""
    jour = jour or timezone.localdate()
    r = TicketRecurrent.objects.select_for_update(of=("self",)).filter(pk=pk, actif=True,
                                                                       prochain_le__lte=jour).first()
    if r is None:
        return None  # déjà traité par un autre passage, ou mis en pause entre-temps
    precedent, ticket = r.dernier_ticket, None
    if precedent and precedent.statut not in Ticket.STATUTS_TERMINES:
        evenement(precedent, _("Nouvelle échéance du ticket récurrent, mais celui-ci est encore ouvert : "
                               "aucun autre ticket n'a été créé."))
    else:
        ticket = creer_ticket(sujet=r.sujet, description=r.description, client=r.client, canal=Ticket.Canal.INTERNE,
                              type=r.type, categorie=r.categorie, priorite=r.priorite,
                              assigne=r.assigne if r.assigne and r.assigne.is_active else None,
                              facturable=r.facturable)
        evenement(ticket, _("Ouvert automatiquement : ticket récurrent, %(frequence)s.") % {"frequence": r.frequence})
        r.dernier_ticket = ticket
        transaction.on_commit(lambda: notifications.nouveau_ticket_equipe(ticket))
    r.dernier_le = jour
    r.programmer(jour)
    r.save(update_fields=["dernier_ticket", "dernier_le", "prochain_le"])
    return ticket
