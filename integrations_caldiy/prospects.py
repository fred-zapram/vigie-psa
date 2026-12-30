"""Réservation cal.diy → client du PSA.

Tout ce que contient une réservation est déclaré par un inconnu : l'adresse mail n'est pas vérifiée. Un
contact connu peut ouvrir un compte sur le portail (support.public.eligible) ; on n'ajoute donc jamais un
contact à un client existant sur la seule foi d'un nom, ni quand son inscription libre est fermée.
"""
from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.utils import formats, timezone
from django.utils.translation import gettext as _

from clients.models import DOMAINES_PUBLICS, Client, Contact, DomaineMail, Note, domaine_de
from commercial.models import Activite
from importation.champs import normaliser
from integrations.models import Integration, JournalSynchro
from integrations.registre import actif, connecteur

from .connecteur import ACTION_RESERVATION

ANNULATIONS = ("BOOKING_CANCELLED", "BOOKING_REJECTED")
FORMES_JURIDIQUES = {"sarl", "sas", "sasu", "eurl", "sa", "sci", "ei"}
QUESTIONS_ENTREPRISE = {"entreprise", "societe", "raison sociale", "organisation", "company", "nom de l entreprise",
                        "nom de la societe", "company name", "organization"}
QUESTIONS_TELEPHONE = {"attendeephonenumber", "smsremindernumber", "telephone", "phone", "mobile", "portable",
                       "phone number", "numero de telephone"}


def marque(uid):
    """Repère de l'activité, commun avec les rendez-vous commerciaux du portail (support.rendezvous)."""
    return f"Réservation cal.diy {uid}"


# --- Lecture de la réservation ----------------------------------------------------

def _valeur(reponse):
    if isinstance(reponse, dict):
        reponse = reponse.get("value")
        if isinstance(reponse, dict):  # lieu « téléphone » : {"value": "phone", "optionValue": "+33…"}
            reponse = reponse.get("optionValue")
    return str(reponse).strip() if isinstance(reponse, (str, int)) else ""


def _reponse(reponses, questions):
    """Première réponse non vide dont l'identifiant ou l'intitulé de la question est attendu."""
    for cle, reponse in reponses.items():
        libelle = reponse.get("label") if isinstance(reponse, dict) else ""
        if normaliser(cle) in questions or normaliser(libelle) in questions:
            if valeur := _valeur(reponse):
                return valeur
    return ""


def _prenom_nom(complet):
    """« Sophie Duval » ou « DUVAL Sophie » → ("Sophie", "Duval")."""
    mots = complet.split()
    if len(mots) < 2:
        return "", complet.strip()
    capitales = [m for m in mots if m.isupper() and len(m) > 1]
    if capitales and len(capitales) < len(mots) and mots[:len(capitales)] == capitales:
        return " ".join(mots[len(capitales):]), " ".join(capitales)
    return mots[0], " ".join(mots[1:])


@dataclass
class Demande:
    email: str = ""
    nom_complet: str = ""
    entreprise: str = ""
    telephone: str = ""
    titre: str = ""
    message: str = ""
    lieu: str = ""
    responsable: object = None
    prenom: str = field(init=False, default="")
    nom: str = field(init=False, default="")

    def __post_init__(self):
        self.prenom, self.nom = _prenom_nom(self.nom_complet)

    @property
    def qui(self):
        return self.nom_complet or self.email

    @property
    def domaine(self):
        """Domaine de l'adresse, vide pour une messagerie grand public."""
        d = domaine_de(self.email)
        return "" if d in DOMAINES_PUBLICS else d


def lire(infos):
    reponses = infos["reponses"]
    email = infos["email"].strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        email = ""
    organisateur = infos["organisateur"]
    return Demande(
        email=email if len(email) <= 254 else "", nom_complet=" ".join(infos["nom"].split())[:190],
        entreprise=" ".join(_reponse(reponses, QUESTIONS_ENTREPRISE).split())[:200],
        telephone=_reponse(reponses, QUESTIONS_TELEPHONE)[:30], titre=infos["titre"], message=infos["notes"].strip(),
        lieu=infos["lieu"],
        responsable=get_user_model().objects.filter(email__iexact=organisateur, is_staff=True, is_active=True).first()
        if organisateur else None)


# --- Recherche du client ----------------------------------------------------------

def _entreprise(texte):
    mots = normaliser(texte).split()
    return " ".join(m for m in mots if m not in FORMES_JURIDIQUES) or " ".join(mots)


def _seul(clients):
    clients = list(clients[:2])
    return clients[0] if len(clients) == 1 else None


def _par_email(demande):
    clients = list(Client.objects.filter(Q(contacts__email__iexact=demande.email) | Q(email__iexact=demande.email))
                   .distinct().order_by("pk"))
    if len(clients) < 2:
        return clients[0] if clients else None
    par_domaine = DomaineMail.client_pour(demande.email)
    return par_domaine if par_domaine in clients else next(
        (c for c in clients if c.statut == Client.Statut.CLIENT), clients[0])


def _par_domaine(demande):
    fin = f"@{demande.domaine}"
    return DomaineMail.client_pour(demande.email) or _seul(
        Client.objects.filter(Q(contacts__email__iendswith=fin) | Q(email__iendswith=fin)).distinct())


def _par_nom(demande):
    if demande.entreprise:
        cherche = {_entreprise(demande.entreprise)}
        types = [Client.Type.PROFESSIONNEL]
    elif demande.prenom and not demande.domaine:
        cherche = {normaliser(f"{demande.prenom} {demande.nom}"), normaliser(f"{demande.nom} {demande.prenom}")}
        types = [Client.Type.PARTICULIER]
    else:
        return None
    trouves = [c for c in Client.objects.filter(type__in=types) if (
        _entreprise(c.nom) if demande.entreprise else normaliser(c.nom)) in cherche]
    return trouves[0] if len(trouves) == 1 else None


def trouver(demande):
    """(client, repère) : repère « email », « domaine » ou « nom » ; (None, "") si personne ne correspond."""
    if demande.email and (client := _par_email(demande)):
        return client, "email"
    if demande.domaine and (client := _par_domaine(demande)):
        return client, "domaine"
    if client := _par_nom(demande):
        return client, "nom"
    return None, ""


# --- Écriture ---------------------------------------------------------------------

def _creer_prospect(demande):
    professionnel = bool(demande.entreprise or demande.domaine)
    if professionnel:
        nom = demande.entreprise or demande.domaine
    else:
        nom = f"{demande.nom.upper()} {demande.prenom}".strip() or demande.email
    return Client.objects.create(
        nom=nom[:200], statut=Client.Statut.PROSPECT, source=Client.Source.SITE,
        type=Client.Type.PROFESSIONNEL if professionnel else Client.Type.PARTICULIER,
        categorie="" if professionnel else Client.Categorie.PARTICULIER,
        email=demande.email, telephone=demande.telephone, responsable=demande.responsable)


def _ajouter_contact(demande, client):
    """Rattache la personne au client ; reprend un contact sans client qui porte déjà cette adresse."""
    contact = Contact.objects.filter(email__iexact=demande.email, clients__isnull=True).first() \
        if demande.email else None
    if contact is None:
        contact = Contact.objects.create(
            prenom=demande.prenom[:100], nom=(demande.nom or demande.email)[:100], email=demande.email,
            telephone=demande.telephone)
    contact.clients.add(client)


def _contact_permis(demande, client, repere):
    if repere != "domaine":
        return False
    domaine = DomaineMail.objects.filter(domaine=demande.domaine).first()
    if domaine:
        return domaine.inscription
    return client.statut in (Client.Statut.SUSPECT, Client.Statut.PROSPECT)


def _quand(infos):
    debut = timezone.localtime(infos["debut"])
    return _("%(jour)s à %(heure)s") % {"jour": formats.date_format(debut, "l j F Y"), "heure": f"{debut:%H:%M}"}


def _objet(infos, demande):
    return (_("%(titre)s avec %(qui)s : %(quand)s") % {
        "titre": demande.titre[:80] or _("Rendez-vous"), "qui": demande.qui[:60], "quand": _quand(infos)})[:200]


def _note(infos, demande, client, repere, contact_ajoute):
    lignes = [_("Rendez-vous pris sur cal.diy : %(objet)s.") % {"objet": _objet(infos, demande)}]
    coordonnees = " · ".join(v for v in (demande.nom_complet, demande.entreprise, demande.email, demande.telephone) if v)
    lignes.append(_("Coordonnées saisies : %(valeurs)s") % {"valeurs": coordonnees})
    if demande.lieu:
        lignes.append(_("Lieu : %(lieu)s") % {"lieu": demande.lieu[:300]})
    if demande.message:
        lignes.append(_("Message : %(texte)s") % {"texte": demande.message[:2000]})
    if not repere:
        lignes.append(_("Prospect créé automatiquement : fiche à compléter."))
    elif repere == "nom":
        lignes.append(_("Client retrouvé par son nom seulement : à vérifier. Contact non ajouté."))
    elif repere == "domaine":
        lignes.append(_("Client retrouvé par le domaine de l'adresse. Contact ajouté.") if contact_ajoute else
                      _("Client retrouvé par le domaine de l'adresse. Contact non ajouté : à vérifier."))
    Note.objects.create(client=client, date=timezone.localdate(), type=Note.Type.AUTRE, texte="\n".join(lignes))


def journaliser(message, crees=0, maj=0, ignores=0):
    maintenant = timezone.now()
    integration = connecteur("caldiy").integration
    JournalSynchro.objects.create(
        integration=integration, action=ACTION_RESERVATION, libelle=_("Notification de Cal.diy"),
        origine="evenement", statut="ok", fin=maintenant, message=message, crees=crees, mis_a_jour=maj, ignores=ignores)
    Integration.objects.filter(pk=integration.pk).update(synchro_le=maintenant)


def suivre(infos):
    """Annulation ou déplacement d'une réservation déjà enregistrée ici. Renvoie un résumé, ou None.

    Vaut aussi quand le connecteur a été éteint entre-temps : la relance ne doit pas rester fausse."""
    if infos["evenement"] in ANNULATIONS:
        activites = list(Activite.objects.filter(resultat=marque(infos["uid"]), fait=False))
        for a in activites:
            a.fait, a.resultat = True, marque(infos["uid"]) + _(" : annulée.")
            a.save()
        if not activites:
            return None
        journaliser(_("Rendez-vous annulé : %(objet)s") % {"objet": activites[0].objet}, maj=1)
        return {"rendez_vous": "annulé"}
    if infos["evenement"] == "BOOKING_RESCHEDULED" and infos["ancien_uid"] and infos["debut"]:
        a = Activite.objects.filter(resultat=marque(infos["ancien_uid"]), fait=False).first()
        if a is None:
            return None
        a.objet, a.resultat = _objet(infos, lire(infos)), marque(infos["uid"])
        a.echeance = timezone.localtime(infos["debut"]).date()
        a.save()
        journaliser(_("Rendez-vous déplacé : %(objet)s") % {"objet": a.objet}, maj=1)
        return {"rendez_vous": "déplacé"}
    return None


def enregistrer(infos):
    """Réservation que rien d'autre n'a réclamée (ni ticket, ni portail, ni bon de commande) : retrouve ou
    crée le client et y rattache le rendez-vous. Renvoie un résumé, ou None si le connecteur est éteint.

    À appeler dans une transaction."""
    c = actif("caldiy")
    if c is None:
        return None
    # Une réservation à la fois : deux notifications simultanées ne créent pas deux fois le même prospect.
    Integration.objects.select_for_update().get(pk=c.integration.pk)
    if Activite.objects.filter(resultat__startswith=marque(infos["uid"])).exists():
        return {"deja": True}
    if not c.type_concerne(infos["type"]):
        journaliser(_("Type de rendez-vous « %(type)s » non concerné.") % {"type": infos["type"]}, ignores=1)
        return {"ignore": _("type de rendez-vous non concerné")}
    demande = lire(infos)
    if not demande.qui:
        journaliser(_("Réservation sans nom ni adresse."), ignores=1)
        return {"ignore": _("réservation sans nom ni adresse")}
    if demande.domaine and demande.domaine == domaine_de(settings.SUPPORT_EMAIL):
        journaliser(_("Réservation prise par l'équipe : rien à créer."), ignores=1)
        return {"ignore": _("adresse de l'équipe")}
    client, repere = trouver(demande)
    nouveau = client is None
    if nouveau:
        client = _creer_prospect(demande)
    ajouter = nouveau or _contact_permis(demande, client, repere)
    if ajouter:
        _ajouter_contact(demande, client)
    Activite.objects.create(
        type=Activite.Type.RDV, objet=_objet(infos, demande), client=client, resultat=marque(infos["uid"]),
        echeance=timezone.localtime(infos["debut"]).date(), responsable=demande.responsable or client.responsable)
    _note(infos, demande, client, repere, ajouter)
    journaliser((_("Prospect %(code)s créé : %(nom)s.") if nouveau else
                 _("Rendez-vous rattaché à %(code)s, %(nom)s.")) % {"code": client.code_client, "nom": client.nom},
                crees=int(nouveau), maj=int(not nouveau))
    return {"client": client.code_client, "cree": nouveau}
