"""Planning des projets dans l'agenda de chaque membre de l'équipe.

L'agenda est celui que l'entreprise a connecté dans l'assistant d'installation (Nextcloud,
Infomaniak, Microsoft 365, Google Agenda ou autre serveur CalDAV, voir le paquet ``agendas``).

Ce que reçoit l'agenda d'une personne :
- chaque tâche qui lui est assignée et qui a une date (début et/ou échéance) : sur la journée, ou
  sur un créneau si la tâche a une heure (durée = estimation, une heure sinon) ;
- chaque projet ouvert dont elle est responsable ou membre, sur toute sa durée prévue, en
  « disponible » pour ne pas bloquer ses créneaux de rendez-vous.

Le PSA n'écrit que ce qui a changé (empreinte de l'événement) et efface ce qui ne la concerne
plus (tâche annulée ou réassignée, projet terminé…). La synchronisation part à l'enregistrement
d'une tâche ou d'un projet, et la commande ``projets_synchroniser_agendas`` rattrape le reste
(serveur injoignable un moment…).
"""
import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from agendas import AgendaIndisponible, Evenement, actif, fournisseur  # noqa: F401 (réexportés)
from commandes.agenda import domaine_uid
from config.theme import societe_nom

journal = logging.getLogger(__name__)


def nom_agenda(utilisateur):
    return _("Planning %(societe)s · %(personne)s") % {
        "societe": societe_nom(), "personne": utilisateur.get_full_name() or utilisateur.username}


def preparer(reglage):
    """Crée (et partage si besoin) l'agenda « Planning » de la personne chez le fournisseur choisi."""
    f = fournisseur()
    if not f or not f.configure():
        raise AgendaIndisponible(_("Aucun agenda d'entreprise n'est connecté : le choisir dans l'assistant "
                                   "d'installation (étape Agenda) et déclarer ses variables."))
    agenda = f.preparer(reglage, nom_agenda(reglage.utilisateur))
    if reglage.fournisseur != f.code:
        reglage.evenements.all().delete()
    reglage.agenda, reglage.fournisseur, reglage.actif, reglage.erreur = agenda, f.code, True, ""
    reglage.cree_par_psa = f.prepare_seul
    reglage.save()
    return reglage


# --- Événements ---------------------------------------------------------------

def _lien(chemin):
    return f"{settings.SUPPORT_CRM_URL.rstrip('/')}{chemin}"


def evenement_tache(tache, uid):
    from .chrono import libelle
    from .models import Tache
    debut, fin = tache.jour_debut, tache.jour_fin
    titre = ("✓ " if tache.statut == Tache.Statut.FAITE else "") + libelle(tache)
    url = _lien(f"/projets/taches/{tache.pk}/")
    description = "\n".join(x for x in (
        tache.etape and _("Étape : %(etape)s") % {"etape": tache.etape},
        _("Statut : %(statut)s") % {"statut": tache.get_statut_display()},
        tache.estimation_min and _("Estimation : %(minutes)s min") % {"minutes": tache.estimation_min},
        tache.description, url) if x)
    if tache.heure:
        depart = timezone.make_aware(datetime.combine(debut, tache.heure))
        return Evenement(uid, titre, description, depart, depart + timedelta(minutes=tache.estimation_min or 60),
                         disponible=False, url=url)
    return Evenement(uid, titre, description, debut, fin, disponible=True, url=url)


def evenement_projet(projet, uid):
    debut = projet.date_debut
    fin = max(projet.date_fin_prevue or debut, debut)
    titre = " - ".join(x for x in (projet.numero, projet.client.nom, projet.nom) if x)
    equipe = ", ".join(u.get_full_name() or u.username for u in projet.equipe())
    url = _lien(f"/projets/{projet.pk}/")
    description = "\n".join(x for x in (
        _("Projet %(statut)s") % {"statut": projet.get_statut_display().lower()},
        equipe and _("Équipe : %(equipe)s") % {"equipe": equipe},
        projet.description, url) if x)
    return Evenement(uid, titre, description, debut, fin, disponible=True, url=url)


def evenements_voulus(utilisateur):
    """{clé: (projet_id, Evenement)} : ce que l'agenda de la personne doit contenir."""
    from django.db.models import Q

    from .models import Projet, Tache
    domaine = domaine_uid()
    voulus = {}
    taches = (Tache.objects.filter(assigne=utilisateur).exclude(statut=Tache.Statut.ANNULEE)
              .exclude(projet__statut=Projet.Statut.ANNULE)
              .filter(Q(debut__isnull=False) | Q(echeance__isnull=False))
              .select_related("projet__client"))
    for t in taches:
        voulus[f"tache:{t.pk}"] = (t.projet_id, evenement_tache(t, f"psa-tache-{t.pk}-{utilisateur.pk}@{domaine}"))
    ouverts = [Projet.Statut.A_DEMARRER, Projet.Statut.EN_COURS, Projet.Statut.EN_PAUSE]
    projets = (Projet.objects.filter(statut__in=ouverts, date_debut__isnull=False)
               .filter(Q(responsable=utilisateur) | Q(membres=utilisateur)).distinct()
               .select_related("client", "responsable").prefetch_related("membres", "taches__assigne"))
    for p in projets:
        voulus[f"projet:{p.pk}"] = (p.pk, evenement_projet(p, f"psa-projet-{p.pk}-{utilisateur.pk}@{domaine}"))
    return voulus


def synchroniser(reglage, maintenant=None):
    """Met l'agenda de la personne à jour. Renvoie (écrits, effacés). Lève AgendaIndisponible."""
    from .models import EvenementAgenda
    f = fournisseur()
    if not (f and f.configure() and reglage.pret and reglage.fournisseur == f.code):
        return 0, 0
    maintenant = maintenant or timezone.now()
    voulus = evenements_voulus(reglage.utilisateur)
    deja = {e.cle: e for e in reglage.evenements.all()}
    ecrits = effaces = 0
    try:
        for cle, (projet_id, ev) in voulus.items():
            e = deja.get(cle)
            empreinte = ev.empreinte()
            if e and e.empreinte == empreinte and e.uid == ev.uid:
                continue
            ref = f.ecrire(reglage, ev, e.ref if e else "", maintenant)
            EvenementAgenda.objects.update_or_create(
                agenda=reglage, cle=cle,
                defaults={"uid": ev.uid, "ref": ref or ev.uid, "empreinte": empreinte, "projet_id": projet_id})
            ecrits += 1
        for cle, e in deja.items():
            if cle not in voulus:
                f.effacer(reglage, e.ref or e.uid)
                e.delete()
                effaces += 1
    except AgendaIndisponible as e:
        reglage.erreur = str(e)[:300]
        reglage.save(update_fields=["erreur"])
        raise AgendaIndisponible(_("%(agenda)s a refusé la mise à jour de l'agenda : %(e)s")
                                 % {"agenda": f.nom, "e": e}) from e
    reglage.synchro_le, reglage.erreur = timezone.now(), ""
    reglage.save(update_fields=["synchro_le", "erreur"])
    return ecrits, effaces


def synchroniser_personnes(ids):
    """Synchronise les agendas de ces personnes, sans jamais faire échouer l'écran qui l'a demandé."""
    from .models import AgendaPlanning
    if not ids or not actif():
        return
    for reglage in AgendaPlanning.objects.filter(utilisateur_id__in=ids, actif=True).exclude(agenda=""):
        try:
            synchroniser(reglage)
        except AgendaIndisponible as e:
            journal.warning("Agenda de planning de %s non synchronisé : %s", reglage.utilisateur_id, e)
        except Exception:  # noqa: BLE001 — l'enregistrement de la tâche a déjà réussi
            journal.exception("Agenda de planning de %s non synchronisé", reglage.utilisateur_id)


def apres_validation(ids):
    """Programme la synchronisation pour la fin de la transaction en cours."""
    ids = {i for i in ids if i}
    if ids:
        transaction.on_commit(lambda: synchroniser_personnes(ids))
