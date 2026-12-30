"""Temps d'assistance inclus dans un contrat de maintenance : tant de minutes par utilisateur et par mois.

Contrat.minutes_par_utilisateur × nombre d'utilisateurs = temps inclus du mois civil, mis en commun entre les
utilisateurs et jamais reporté. Les saisies à distance du contrat s'y imputent dans l'ordre des dates ; ce qui dépasse
passe au cumul mensuel (facturation/tickets.py), au taux du contrat.

- Sur place : hors forfait, le temps se facture en entier et ne consomme pas le temps inclus.
- Nombre d'utilisateurs : celui saisi sur le contrat, sinon les utilisateurs couverts du périmètre. Le dernier nombre
  connu du mois compte pour le mois entier (TempsInclusMois) ; un mois entamé n'est pas réduit au prorata.
- Nombre inconnu : rien ne se facture, l'écran « Tickets à facturer » le signale.
- Ticket « non facturable » : son temps s'impute, mais son dépassement n'est pas facturé (geste commercial).
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from clients.models import Contrat

from .models import TempsInclusMois


def concerne(saisie):
    """Cette saisie relève-t-elle d'un contrat au temps inclus limité ?"""
    t = saisie.ticket
    if not t.contrat_id or not t.contrat.temps_limite or not saisie.facturable or saisie.forfait_id:
        return False
    return t.mode_facturation == "contrat" and not saisie.cesu and saisie.date >= t.contrat.temps_inclus_depuis


def sur_place(saisie):
    return saisie.mode == saisie.Mode.SUR_PLACE


def _saisies(contrats):
    from support.models import SaisieTemps
    return SaisieTemps.objects.filter(ticket__contrat__in=contrats, facturable=True, cesu=False, forfait__isnull=True)


def minutes_incluses(contrats):
    """Fonction (contrat, mois) → (utilisateurs, minutes incluses), ou (None, None) si le nombre est inconnu."""
    ids = {c.pk for c in contrats}
    figes = {(m.contrat_id, m.mois): m for m in TempsInclusMois.objects.filter(contrat__in=ids)}
    couverts = dict(Contrat.objects.filter(pk__in=ids).annotate(
        n=Count("utilisateurs_couverts", filter=Q(utilisateurs_couverts__exclu=False))).values_list("pk", "n"))
    en_cours = timezone.localdate().replace(day=1)

    def lire(contrat, mois):
        fige = figes.get((contrat.pk, mois)) if mois < en_cours else None
        if fige:
            return fige.utilisateurs, fige.utilisateurs * fige.minutes_par_utilisateur
        n = contrat.utilisateurs_inclus or couverts.get(contrat.pk) or None
        return (n, n * contrat.minutes_par_utilisateur) if n else (None, None)
    return lire


def repartir(saisies):
    """Pose `depassement_min` sur chaque saisie concernée : les minutes au-delà du temps inclus de son mois, ou tout
    le temps sur place.

    `saisies` doit contenir toutes les saisies pas encore facturées des mois concernés."""
    lots = defaultdict(list)
    for s in saisies:
        if concerne(s) and sur_place(s):
            s.depassement_min = s.duree_facturee_min
        elif concerne(s):
            lots[s.ticket.contrat_id, s.date.replace(day=1)].append(s)
    if not lots:
        return
    contrats = {lot[0].ticket.contrat_id: lot[0].ticket.contrat for lot in lots.values()}
    lire = minutes_incluses(contrats.values())
    # Déjà facturé : seule la part couverte de ces saisies a consommé le temps inclus.
    deja = {(l["ticket__contrat"], l["m"]): l["t"] - l["h"] for l in
            _saisies(contrats).filter(facture__isnull=False, mode="distance").annotate(m=TruncMonth("date")).order_by()
            .values("ticket__contrat", "m").annotate(t=Sum("duree_facturee_min"), h=Sum("hors_forfait_min"))}
    for (pk, mois), lot in lots.items():
        inclus = lire(contrats[pk], mois)[1]
        reste = None if inclus is None else max(0, inclus - deja.get((pk, mois), 0))
        for s in sorted(lot, key=lambda s: (s.date, s.pk)):
            couvert = s.duree_facturee_min if reste is None else min(reste, s.duree_facturee_min)
            s.depassement_min = s.duree_facturee_min - couvert
            if reste is not None:
                reste -= couvert


def depassement(saisie):
    """Minutes à facturer de cette saisie : au-delà du temps inclus (calculé avec tout son mois si besoin), ou tout
    le temps sur place."""
    if not hasattr(saisie, "depassement_min"):
        debut = saisie.date.replace(day=1)
        suivant = (debut + timedelta(days=32)).replace(day=1)
        lot = list(_saisies([saisie.ticket.contrat_id])
                   .filter(facture__isnull=True, date__gte=debut, date__lt=suivant)
                   .select_related("ticket__contrat", "ticket__client"))
        repartir(lot)
        saisie.depassement_min = next((s.depassement_min for s in lot if s.pk == saisie.pk), 0)
    return saisie.depassement_min


def decomptes(debut, fin, client=None):
    """Décompte du mois de chaque contrat à temps limité : inclus, passé à distance, dépassement, saisies."""
    from .tickets import a_facturer
    contrats = (Contrat.objects.filter(type=Contrat.Type.MAINTENANCE, minutes_par_utilisateur__isnull=False,
                                       temps_inclus_depuis__lte=debut, debut__lte=fin, client__cesu=False)
                .filter(Q(fin__isnull=True) | Q(fin__gte=debut)).select_related("client")
                .order_by("client__nom", "debut", "pk"))
    if client is not None:
        contrats = contrats.filter(client=client)
    contrats = list(contrats)
    if not contrats:
        return []
    lire = minutes_incluses(contrats)
    par_contrat = defaultdict(list)
    toutes = list(_saisies(contrats).filter(mode="distance", date__gte=debut, date__lte=fin)
                  .select_related("ticket__contrat", "ticket__client").order_by("date", "pk"))
    repartir([s for s in toutes if not s.facture_id])
    for s in toutes:
        par_contrat[s.ticket.contrat_id].append(s)
    resultat = []
    for c in contrats:
        lot = par_contrat[c.pk]
        utilisateurs, inclus = lire(c, debut)
        passe = sum(s.duree_facturee_min for s in lot)
        resultat.append({
            "contrat": c, "saisies": lot, "utilisateurs": utilisateurs, "inclus": inclus, "passe": passe,
            "reste": None if inclus is None else max(0, inclus - passe),
            "facture": sum(s.hors_forfait_min for s in lot if s.facture_id),
            "a_facturer": sum(s.depassement_min for s in lot if not s.facture_id and a_facturer(s)[0]),
        })
    return resultat


def figer(jour=None):
    """Note le nombre d'utilisateurs du mois en cours de chaque contrat (tâche support_automatismes). Un mois passé
    ne bouge plus. Renvoie le nombre de contrats notés."""
    jour = jour or timezone.localdate()
    mois = jour.replace(day=1)
    contrats = list(Contrat.objects.filter(type=Contrat.Type.MAINTENANCE, minutes_par_utilisateur__isnull=False,
                                           temps_inclus_depuis__lte=mois, debut__lte=jour)
                    .filter(Q(fin__isnull=True) | Q(fin__gte=jour)))
    lire, n = minutes_incluses(contrats), 0
    for c in contrats:
        utilisateurs = lire(c, mois)[0]
        if utilisateurs:
            TempsInclusMois.objects.update_or_create(contrat=c, mois=mois, defaults={
                "utilisateurs": utilisateurs, "minutes_par_utilisateur": c.minutes_par_utilisateur})
            n += 1
    return n
