"""Facturation du temps passé sur les tickets : cumul mensuel par client.

Chaque ticket est soit rattaché à un contrat, soit « facturable au mois » (case cochée par défaut) :
- forfait d'heures prépayé : le temps est décompté du forfait ; une fois le forfait épuisé, le
  dépassement passe au cumul mensuel (sauf si la case « facturable » est décochée) ;
- maintenance ou forfait de prestation : le temps est inclus, rien n'est facturé en plus ; si la maintenance
  limite le temps par utilisateur, le dépassement du mois et le temps sur place se facturent (voir inclus.py) ;
- régie : le temps passe au cumul mensuel, au taux horaire du contrat s'il en a un ;
- sans contrat : cumul mensuel si la case est cochée, sinon rien (geste commercial).

Les déplacements (saisies sur place) se facturent toujours en plus, quel que soit le contrat, sauf
ticket non facturé. Le tarif horaire vient du catalogue (articles SUPPORT-DISTANCE et SUPPORT-SUR-PLACE,
réglables, avec un article à part en option pour les particuliers) ou du contrat. Le PSA prépare la
facture ; Pennylane la numérote et l'émet, comme les autres.
Un client employeur CESU ne se facture pas : ses saisies gardent la marque `cesu`, si bien qu'elles ne
redeviennent pas à facturer le jour où la case de sa fiche est décochée.
Une saisie reprise sur une facture n'y revient plus, sauf si la facture est abandonnée ou annulée par
un avoir.
"""
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from . import inclus
from .models import TAUX_TVA, Facture, arrondi
from django.utils.formats import date_format, number_format
from django.utils.translation import gettext as _, get_language, ngettext
from langues.services import en_langue_documents

def nom_du_mois(d):
    return date_format(d, "YEAR_MONTH_FORMAT").lower() if get_language() == "fr" else date_format(d, "YEAR_MONTH_FORMAT")


def bornes_du_mois(d):
    debut = d.replace(day=1)
    suivant = (debut + timedelta(days=32)).replace(day=1)
    return debut, suivant - timedelta(days=1)


def mois_precedent(jour=None):
    jour = jour or timezone.localdate()
    return bornes_du_mois(jour.replace(day=1) - timedelta(days=1))


def lire_mois(texte, defaut=None):
    """« 2027-01 » → (01/01/2027, 31/01/2027) ; sinon le mois précédent."""
    try:
        annee, mois = (int(x) for x in str(texte or "").split("-")[:2])
        return bornes_du_mois(date(annee, mois, 1))
    except (TypeError, ValueError):
        return defaut or mois_precedent()


# --- Ce qui se facture ---------------------------------------------------------------------------

def a_facturer(saisie):
    """(temps, déplacement) : ce que cette saisie apporte au cumul mensuel."""
    t = saisie.ticket
    if saisie.facture_id or not t.client_id or not saisie.facturable:
        return False, False
    if saisie.cesu or t.client.cesu:
        return False, False
    mode = t.mode_facturation
    if mode == "non_facture":
        return False, False
    if saisie.forfait_id:  # seul le dépassement du solde se facture, si le ticket est facturable
        temps = saisie.hors_forfait_min > 0 and t.facturable
    elif inclus.concerne(saisie):
        temps = t.facturable and inclus.depassement(saisie) > 0
    else:
        temps = saisie.duree_facturee_min > 0 and (mode == "mensuel" or (mode == "forfait" and t.facturable))
    deplacement = bool(saisie.frais_deplacement)
    return temps, deplacement


def minutes_a_facturer(saisie):
    if inclus.concerne(saisie):
        return inclus.depassement(saisie)
    return saisie.hors_forfait_min if saisie.forfait_id else saisie.duree_facturee_min


def saisies_a_facturer(fin, client=None):
    """Saisies pas encore facturées jusqu'à la fin du mois (les oubliées des mois d'avant comprises)."""
    from support.models import SaisieTemps
    qs = (SaisieTemps.objects.filter(facture__isnull=True, date__lte=fin, ticket__client__isnull=False,
                                      cesu=False, ticket__client__cesu=False)
          .select_related("ticket__contrat", "ticket__client", "ticket__site", "forfait")
          .order_by("ticket__client__nom", "ticket__numero", "date", "id"))
    if client is not None:
        qs = qs.filter(ticket__client=client)
    saisies = list(qs)
    inclus.repartir(saisies)
    return _sans_facture_a_zero([s for s in saisies if any(a_facturer(s))])


def minimum_distance(ticket):
    """Minutes facturées au moins pour ce ticket à distance (option FACTURATION_MINIMUM_DISTANCE_MIN), sinon 0.

    Seulement pour une entreprise, sur un ticket sans contrat : un contrat a ses propres règles et un
    particulier a son tarif."""
    if ticket.contrat_id or not ticket.client_id or ticket.client.est_particulier:
        return 0
    return settings.FACTURATION_MINIMUM_DISTANCE_MIN


def _releve_du_minimum(saisie):
    return bool(saisie.mode == saisie.Mode.DISTANCE and not saisie.forfait_id and minimum_distance(saisie.ticket))


def minutes_avec_minimum(ticket, minutes):
    """Minutes à facturer pour un ticket à distance, minimum compris. Le minimum n'est dû qu'une fois : la suite d'un
    ticket déjà facturé s'impute d'abord sur la première heure (0 si elle la couvre)."""
    minimum = minimum_distance(ticket)
    deja = (ticket.saisies_temps.filter(facture__isnull=False, mode="distance", facturable=True, forfait__isnull=True,
                                        cesu=False).aggregate(t=Sum("duree_facturee_min"))["t"] or 0)
    return max(minimum, deja + minutes) - (max(minimum, deja) if deja else 0)


def _sans_facture_a_zero(saisies):
    """Retire les clients dont tout le temps tient dans un minimum déjà facturé : il partira avec leur prochaine
    facture, plutôt que sur une facture à 0 €."""
    if not settings.FACTURATION_MINIMUM_DISTANCE_MIN:
        return saisies
    tickets, garder = {}, set()
    for s in saisies:
        if a_facturer(s)[0] and not a_facturer(s)[1] and _releve_du_minimum(s):
            tickets.setdefault(s.ticket, []).append(s)
        else:
            garder.add(s.ticket.client_id)
    for t, lot in tickets.items():
        if t.client_id not in garder and minutes_avec_minimum(t, sum(minutes_a_facturer(s) for s in lot)):
            garder.add(t.client_id)
    return [s for s in saisies if s.ticket.client_id in garder]


def article_horaire(mode):
    from catalogue.models import Article
    from support.models import SaisieTemps
    refs = [settings.FACTURATION_ARTICLE_HEURE_DISTANCE]
    if mode == SaisieTemps.Mode.SUR_PLACE:
        refs.insert(0, settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE)
    for ref in refs:
        a = Article.objects.filter(reference=ref, actif=True).first()
        if a and a.prix_vente_ht is not None:
            return a
    return None


def article_tranche(client):
    """Option FACTURATION_ARTICLE_TRANCHE_PARTICULIER : article qui vaut 30 min à distance d'un particulier, ou None."""
    from catalogue.models import Article
    if not settings.FACTURATION_ARTICLE_TRANCHE_PARTICULIER or client is None or not client.est_particulier:
        return None
    return Article.objects.filter(
        reference=settings.FACTURATION_ARTICLE_TRANCHE_PARTICULIER, actif=True, prix_vente_ht__isnull=False).first()


def tarif_particulier_sur_place(saisie):
    """Vrai si l'heure vient de l'option FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER (pas d'un contrat)."""
    contrat = saisie.ticket.contrat
    return bool(settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER and saisie.mode == saisie.Mode.SUR_PLACE
                and saisie.ticket.client.est_particulier
                and (contrat is None or contrat.taux_horaire_ht is None))


def reference_horaire(saisie):
    """Référence de l'article à compléter au catalogue quand le tarif de cette saisie manque."""
    if saisie.mode != saisie.Mode.SUR_PLACE:
        return settings.FACTURATION_ARTICLE_HEURE_DISTANCE
    if tarif_particulier_sur_place(saisie):
        return settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER
    return settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE


def taux_horaire(saisie):
    """Prix HT d'une heure pour cette saisie : contrat (régie, dépassement), sinon catalogue."""
    contrat = saisie.ticket.contrat
    if contrat is not None and contrat.taux_horaire_ht is not None:
        return contrat.taux_horaire_ht
    if saisie.mode == saisie.Mode.DISTANCE:
        tranche = article_tranche(saisie.ticket.client)
        if tranche:
            return tranche.prix_vente_ht * 2
    if tarif_particulier_sur_place(saisie):  # article absent ou sans prix : signalé, jamais le tarif des entreprises
        from catalogue.models import Article
        return Article.objects.filter(reference=settings.FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER,
                                      actif=True).values_list("prix_vente_ht", flat=True).first()
    article = article_horaire(saisie.mode)
    return article.prix_vente_ht if article else None


def prix_deplacement_ht(saisie, taux_tva):
    """La grille est en HT pour un professionnel et en TTC pour un particulier."""
    prix = saisie.frais_deplacement or Decimal("0")
    if saisie.ticket.client.est_particulier:
        taux = TAUX_TVA.get(taux_tva, (Decimal("0"),))[0]
        prix = arrondi(prix / (1 + taux))
    return prix


def _jours(dates):
    return ", ".join(f"{d:%d/%m}" for d in sorted(set(dates)))


def lignes(saisies, taux_tva):
    """Lignes de facture des saisies (un client) → (lignes, problèmes).

    Temps : une ligne par ticket et par mode (à distance, sur place), en heures. Déplacements : une
    ligne par intervention sur place. Au tarif des particuliers, le temps sur place tient en un montant."""
    from support.models import Contrat, SaisieTemps, duree_lisible
    groupes, deplacements, problemes = OrderedDict(), [], []
    for s in saisies:
        temps, deplacement = a_facturer(s)
        if temps:
            groupes.setdefault((s.ticket, s.mode, taux_horaire(s)), []).append(s)
        if deplacement:
            deplacements.append(s)
    resultat = []
    for (t, mode, taux), lot in groupes.items():
        passe = minutes = sum(minutes_a_facturer(s) for s in lot)
        if all(_releve_du_minimum(s) for s in lot):
            minutes = minutes_avec_minimum(t, passe)
        libelle = f"{t.reference} · {t.sujet} : " + (
            _("intervention sur place") if mode == SaisieTemps.Mode.SUR_PLACE else _("assistance à distance"))
        libelle += f", {duree_lisible(passe)} ({_jours(s.date for s in lot)})"
        if minutes > passe:
            libelle += _(", minimum de %(duree)s") % {"duree": duree_lisible(minutes)}
        elif minutes < passe:
            libelle += _(", minimum déjà facturé")
        if any(s.forfait_id for s in lot) or (t.contrat_id and t.contrat.type == Contrat.Type.HEURES):
            libelle += _(", hors forfait")
        elif inclus.concerne(lot[0]) and mode == SaisieTemps.Mode.DISTANCE:
            libelle += _(", au-delà du temps inclus")
        if taux is None:
            ref = reference_horaire(lot[0])
            problemes.append((_("Tarif horaire manquant pour %(reference)s : renseigner le prix de vente de l'article %(ref)s au catalogue, ou le taux horaire du contrat.") % {"reference": t.reference, "ref": ref}))
            taux = Decimal("0")
        quantite = (Decimal(minutes) / 60).quantize(Decimal("0.01"))
        if taux and tarif_particulier_sur_place(lot[0]):
            # Le particulier paie un prix TTC rond : 2 h à 83,33 € HT feraient 199,99 € au lieu de 200 €.
            tva = 1 + TAUX_TVA.get(taux_tva, (Decimal("0"),))[0]
            heure_ttc = arrondi(taux * tva)
            precision = _(", à %(prix)s € TTC l'heure") % {"prix": number_format(heure_ttc, 2)}
            resultat.append((libelle[:250 - len(precision)] + precision, Decimal("1"),
                             arrondi(quantite * heure_ttc / tva), "forfait", taux_tva))
            continue
        resultat.append((libelle, quantite, taux, "heure", taux_tva))
    for s in deplacements:
        t = s.ticket
        lieu = f", {t.site.nom}" if t.site_id and t.site.nom else ""
        resultat.append(((_("Déplacement du %(date)s%(lieu)s (%(reference)s)") % {"date": date_format(s.date, "SHORT_DATE_FORMAT"), "lieu": lieu, "reference": t.reference}), Decimal("1"),
                         prix_deplacement_ht(s, taux_tva), "", taux_tva))
    return resultat, problemes


def resume_du_mois(fin):
    """Ce qui attend d'être facturé, client par client, pour l'écran « Tickets à facturer »."""
    from support.models import SaisieTemps
    from .services import taux_tva_defaut
    taux_tva = taux_tva_defaut()
    par_client = OrderedDict()
    for s in saisies_a_facturer(fin):
        par_client.setdefault(s.ticket.client, []).append(s)
    resume = []
    for client, saisies in par_client.items():
        lgn, problemes = lignes(saisies, taux_tva)
        temps = [s for s in saisies if a_facturer(s)[0]]
        tickets = OrderedDict((s.ticket.numero, s.ticket) for s in saisies)
        resume.append({
            "client": client, "saisies": saisies, "tickets": list(tickets.values()),
            "distance_min": sum(minutes_a_facturer(s) for s in temps if s.mode == SaisieTemps.Mode.DISTANCE),
            "sur_place_min": sum(minutes_a_facturer(s) for s in temps if s.mode == SaisieTemps.Mode.SUR_PLACE),
            "deplacements": sum((l[2] for l in lgn if l[3] == ""), Decimal("0")),
            "total_ht": sum((arrondi(q * p) for _, q, p, _, _ in lgn), Decimal("0")),
            "lignes": [{"libelle": l, "quantite": q, "prix": p, "heures": u == "heure", "total": arrondi(q * p)}
                       for l, q, p, u, _ in lgn],
            "problemes": problemes,
            "anciennes": sum(1 for s in saisies if s.date < fin.replace(day=1)),
        })
    return resume


# --- Préparation de la facture ------------------------------------------------------------------

def _mentions_temps_inclus(client, debut, saisies):
    """Décompte de chaque mois dont un dépassement est facturé, avec le détail des interventions."""
    from support.models import duree_lisible
    concernes = {(s.ticket.contrat_id, s.date.replace(day=1)) for s in saisies
                 if inclus.concerne(s) and not inclus.sur_place(s) and a_facturer(s)[0]}
    texte = ""
    for mois in sorted({m for _pk, m in concernes}):
        for d in inclus.decomptes(*bornes_du_mois(mois), client):
            if (d["contrat"].pk, mois) not in concernes:
                continue
            par_ticket = OrderedDict()
            for s in d["saisies"]:
                par_ticket.setdefault(s.ticket.reference, []).append(s)
            detail = ", ".join(f"{ref} {duree_lisible(sum(s.duree_facturee_min for s in lot))} "
                               f"({_jours(s.date for s in lot)})" for ref, lot in par_ticket.items())
            texte += "\n" + ngettext(
                "Assistance de %(mois)s : %(passe)s passées pour %(inclus)s incluses (%(n)s utilisateur × "
                "%(minutes)s min). Détail : %(detail)s.",
                "Assistance de %(mois)s : %(passe)s passées pour %(inclus)s incluses (%(n)s utilisateurs × "
                "%(minutes)s min). Détail : %(detail)s.", d["utilisateurs"]) % {
                "mois": nom_du_mois(mois), "passe": duree_lisible(d["passe"]), "inclus": duree_lisible(d["inclus"]),
                "n": d["utilisateurs"], "minutes": d["inclus"] // d["utilisateurs"], "detail": detail}
    return texte


def _mentions(client, debut, fin, saisies):
    from support.models import Contrat, duree_lisible, solde_forfait_minutes
    refs = ", ".join(dict.fromkeys(s.ticket.reference for s in saisies))
    from support.models import conditions_arrondi
    regles = {c.regle_arrondi_lisible for c in (conditions_arrondi(s.contrat_arrondi) for s in saisies) if c}
    if regles and all(conditions_arrondi(s.contrat_arrondi) for s in saisies) and len(regles) == 1:
        regle = _("Temps compté %(regle)s.") % {"regle": regles.pop()}
    elif regles:
        regle = _("Temps compté selon les règles d'arrondi de chaque contrat.")
    else:
        regle = (_("Temps compté par tranche de 30 min entamée à distance, une heure minimum sur place.")
                 if article_tranche(client) else
                 _("Temps compté au quart d'heure entamé, une heure minimum sur place."))
    texte = _("Interventions de %(nom_du_mois)s : %(refs)s.") % {"nom_du_mois": nom_du_mois(debut), "refs": refs} + " " + regle
    minimum = max((minimum_distance(s.ticket) for s in saisies if _releve_du_minimum(s)), default=0)
    if minimum:
        texte += " " + _("À distance hors contrat : %(duree)s minimum par ticket.") % {"duree": duree_lisible(minimum)}
    if any(s.date < debut for s in saisies):
        texte += _(" Comprend des interventions antérieures pas encore facturées.")
    texte += _mentions_temps_inclus(client, debut, saisies)
    forfaits = [c for c in client.contrats.filter(type=Contrat.Type.HEURES) if c.en_cours(fin)]
    for c in forfaits:
        texte += ("\n" + _("Forfait d'heures en cours : %(duree)s restantes")
                  % {"duree": duree_lisible(max(solde_forfait_minutes(c), 0))}
                  + ((_(" (valable jusqu'au %(fin)s).") % {"fin": date_format(c.fin, "SHORT_DATE_FORMAT")}) if c.fin else "."))
    return texte


@transaction.atomic
@en_langue_documents
def preparer_facture(client, fin, utilisateur=None):
    """Facture d'interventions du client pour le mois qui finit à `fin` (à émettre, sans appel à Pennylane)."""
    from .services import _nouvelle_facture, refuser_cesu, taux_tva_defaut
    refuser_cesu(client)
    debut, fin = bornes_du_mois(fin)
    saisies = saisies_a_facturer(fin, client)
    if not saisies:
        raise ValidationError((_("Rien à facturer pour %(client)s en %(nom_du_mois)s.") % {"client": client, "nom_du_mois": nom_du_mois(debut)}))
    taux_tva = taux_tva_defaut()
    lgn, problemes = lignes(saisies, taux_tva)
    if problemes:
        raise ValidationError(problemes[0])
    base = client.code_client or f"CLIENT{client.pk}"
    facture = _nouvelle_facture(
        None, Facture.Genre.TICKETS, f"T{fin:%Y%m}{{n}}", lgn, utilisateur, client=client, base=base,
        premier_sans_numero=True, periode_debut=debut, periode_fin=fin,
        objet=(_("Interventions de %(nom_du_mois)s") % {"nom_du_mois": nom_du_mois(debut)}), mentions=_mentions(client, debut, fin, saisies))
    from support.models import SaisieTemps
    SaisieTemps.objects.filter(pk__in=[s.pk for s in saisies]).update(facture=facture)
    for s in saisies:  # part facturée d'une saisie à cheval sur le temps inclus : le reste a consommé ce temps
        if inclus.concerne(s):
            SaisieTemps.objects.filter(pk=s.pk).update(hors_forfait_min=minutes_a_facturer(s) if a_facturer(s)[0] else 0)
    return facture


def preparer_tout(fin, utilisateur=None):
    """Prépare la facture de chaque client qui a du temps à facturer. Renvoie (factures, erreurs)."""
    factures, erreurs = [], []
    for r in resume_du_mois(fin):
        try:
            factures.append(preparer_facture(r["client"], fin, utilisateur))
        except ValidationError as e:
            erreurs.append(f"{r['client']} : {' '.join(e.messages)}")
    return factures, erreurs


def liberer(facture):
    """Facture abandonnée ou annulée par un avoir : son temps redevient à facturer."""
    from support.models import SaisieTemps
    SaisieTemps.objects.filter(facture=facture, forfait__isnull=True).update(hors_forfait_min=0)
    SaisieTemps.objects.filter(facture=facture).update(facture=None)
