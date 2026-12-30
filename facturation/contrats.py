"""Facturation des contrats récurrents (option « contrats_recurrents ») et contrôle du parc (« controle_parc »).

Un contrat reçoit des conditions (ConditionsContrat) : périodicité (mensuelle, trimestrielle, semestrielle,
annuelle), terme à échoir ou échu, durée d'engagement et reconduction, lignes à prix mensuel, règles
d'arrondi du temps. Chaque période due devient une « échéance de contrat » : une Facture à émettre, que
Pennylane numérote et émet comme les mensualités des devis.

Contrôle du parc : une ligne peut être liée à un compteur du périmètre (appareils, ordinateurs,
utilisateurs…). Si les quantités facturées ne correspondent plus à ce que remontent les outils (Datto,
Mosyle…), l'échéance n'est pas préparée et le contrat est signalé ; on aligne les quantités ou on force.
"""
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import (ConditionsContrat, Echeancier, Facture, LigneContrat, SuspensionContrat, SuspensionLigne, arrondi,
                     option_active)

DETAIL_MAX = 60  # lignes de périmètre au plus dans le texte libre de la facture


def _date(d):
    return d.strftime("%d/%m/%Y")


def _nb(d):
    """2.00 → « 2 », 2.50 → « 2,5 »."""
    return f"{Decimal(d).normalize():f}".replace(".", ",")


def contrats_actifs():
    return option_active("contrats_recurrents")


def controle_actif(conditions):
    return option_active("controle_parc") and conditions.controle_parc


def ouvrir_conditions(contrat):
    """Conditions du contrat, créées au premier besoin (TVA du réglage Pennylane)."""
    from .services import taux_tva_defaut
    from django.conf import settings
    conditions, _ = ConditionsContrat.objects.get_or_create(
        contrat=contrat, defaults={"taux_tva": taux_tva_defaut(), "facturer": not contrat.client.cesu,
                                   "delai_paiement": getattr(settings, "FACTURATION_DELAI_PAIEMENT", 30)})
    return conditions


# --- Parc ----------------------------------------------------------------------------------------

def quantites_parc(contrat):
    """Compteurs du périmètre du contrat, par code de LigneContrat.Compteur."""
    appareils = list(contrat.appareils_couverts.filter(retire_le__isnull=True).values_list("type", flat=True))
    par_type = Counter(appareils)
    resultat = {code: par_type.get(code, 0) for code in ("ordinateur", "mobile", "tablette", "serveur", "reseau")}
    resultat["appareils"] = len(appareils)
    resultat["utilisateurs"] = contrat.utilisateurs_couverts.filter(exclu=False).count()
    resultat["services"] = sum(contrat.services_couverts.values_list("quantite", flat=True))
    return resultat


def comparaison(conditions):
    """[(ligne, quantité facturée, quantité remontée, écart)] des lignes liées à un compteur."""
    lignes = [l for l in conditions.lignes.all() if l.compteur and l.statut() != LigneContrat.Statut.FERMEE]
    if not lignes:
        return []
    parc = quantites_parc(conditions.contrat)
    resultat = []
    for l in lignes:
        remontee = Decimal(parc.get(l.compteur, 0))
        resultat.append((l, l.quantite, remontee, remontee - l.quantite))
    return resultat


def ecarts(conditions):
    """Lignes dont la quantité ne correspond pas au parc (vide si le contrôle n'est pas actif)."""
    if not controle_actif(conditions):
        return []
    return [c for c in comparaison(conditions) if c[3] != 0]


@transaction.atomic
def aligner_sur_parc(conditions):
    """Met la quantité de chaque ligne liée à un compteur au niveau du parc. Renvoie les lignes changées."""
    changees = []
    for ligne, _, remontee, ecart in comparaison(conditions):
        if ecart:
            ligne.quantite = remontee
            ligne.save(update_fields=["quantite"])
            changees.append(ligne)
    return changees


def detail_perimetre(contrat):
    """Texte du périmètre couvert, pour le texte libre de la facture."""
    appareils = list(contrat.appareils_couverts.filter(retire_le__isnull=True).order_by("type", "nom"))
    utilisateurs = [u.contact for u in contrat.utilisateurs_couverts.filter(exclu=False).select_related("contact")]
    services = list(contrat.services_couverts.all())
    lignes = []
    if appareils:
        lignes.append(f"Appareils couverts ({len(appareils)}) :")
        for a in appareils:
            desc = " · ".join(x for x in (a.get_type_display(), a.nom or a.modele, a.numero_serie) if x)
            lignes.append(f"- {desc}")
    if utilisateurs:
        lignes.append(f"Utilisateurs couverts ({len(utilisateurs)}) : " + ", ".join(str(u) for u in utilisateurs))
    if services:
        lignes.append("Services couverts : " + ", ".join(f"{s.libelle} × {s.quantite}" for s in services))
    if len(lignes) > DETAIL_MAX:
        reste = len(lignes) - DETAIL_MAX
        lignes = lignes[:DETAIL_MAX] + [f"… et {reste} autres lignes (détail sur demande)."]
    return "\n".join(lignes)


# --- Échéances -----------------------------------------------------------------------------------

def reference_base(contrat):
    return contrat.client.code_client or f"CLIENT{contrat.client_id}"


def _mois_texte(n):
    return f"{n} mois"


@transaction.atomic
def preparer_echeance(conditions, debut, fin, fraction=Decimal("1"), utilisateur=None, forcer=False):
    """Facture « à émettre » d'une période du contrat. `forcer` passe outre un écart avec le parc."""
    from .services import _nouvelle_facture
    contrat = conditions.contrat
    if contrat.factures_psa.filter(genre=Facture.Genre.CONTRAT, periode_debut=debut).exclude(
            statut=Facture.Statut.ANNULEE).exists():
        raise ValidationError(f"L'échéance du {_date(debut)} existe déjà.")
    lignes_contrat = list(conditions.lignes.all())
    if not lignes_contrat:
        raise ValidationError("Le contrat n'a aucune ligne à facturer.")
    jours_periode = (fin - debut).days + 1
    en_service = [(l, l.jours_en_service(debut, fin)) for l in lignes_contrat]
    en_service = [(l, j) for l, j in en_service if j]
    if not en_service:
        raise ValidationError(f"Aucune ligne n'est en service du {_date(debut)} au {_date(fin)}.")
    if not forcer and ecarts(conditions):
        raise ValidationError("Les quantités du contrat ne correspondent pas au parc : aligner ou forcer.")
    mois = conditions.periodicite
    periode = f" : du {_date(debut)} au {_date(fin)}"
    if fraction != 1:
        periode += f" (prorata {fraction * 100:.0f} %)".replace(".", ",")
    lignes = []
    for l, jours in en_service:
        # Ligne ouverte, fermée ou suspendue en cours de période : facturée au prorata de ses jours.
        part = fraction if jours == jours_periode else fraction * Decimal(jours) / Decimal(jours_periode)
        prix = arrondi(l.prix_net * mois * part)
        libelle = l.libelle + (f" ({_mois_texte(mois)})" if mois > 1 else "") + periode
        if l.remise:
            libelle += f" (remise {_nb(l.remise)} %)"
        if jours != jours_periode:
            libelle += f" ({jours} j en service sur {jours_periode})"
        lignes.append((libelle, l.quantite, prix, l.unite, conditions.taux_tva, l.description))
    titre = contrat.intitule or contrat.get_type_display()
    mentions = f"Contrat « {titre} » du {_date(contrat.debut)}, période du {_date(debut)} au {_date(fin)}."
    if conditions.engagement_termine(debut):
        mentions += " " + _("Sans engagement depuis le %(date)s, reconduit mois par mois.") % {
            "date": _date(conditions.fin_premier_engagement + timedelta(days=1))}
    elif conditions.engagement_mois:
        mentions += f" Engagement de {conditions.engagement_mois} mois, échéance le " \
                    f"{_date(conditions.echeance_engagement(debut))}."
    if conditions.detail_perimetre and option_active("controle_parc"):
        detail = detail_perimetre(contrat)
        if detail:
            mentions += "\n" + detail
    date = debut if conditions.terme == Echeancier.Terme.ECHOIR else fin + timedelta(days=1)
    return _nouvelle_facture(
        None, Facture.Genre.CONTRAT, f"CT{contrat.pk}-{debut:%Y%m%d}", lignes, utilisateur,
        client=contrat.client, base=reference_base(contrat), contrat=contrat,
        date=max(date, timezone.localdate()), periode_debut=debut, periode_fin=fin,
        objet=f"{titre}, {debut:%m/%Y}"[:250], mentions=mentions)


def a_facturer(jusquau=None):
    """[(conditions, périodes dues, écarts)] des contrats en facturation."""
    if not contrats_actifs():
        return []
    resultat = []
    for c in (ConditionsContrat.objects.filter(facturer=True).select_related("contrat__client")
              .prefetch_related("lignes__suspensions", "contrat__suspensions")):
        periodes = c.periodes_a_facturer(jusquau)
        if periodes and c.lignes.exists():
            resultat.append((c, periodes, ecarts(c)))
    return resultat


def generer_echeances(jusquau=None, utilisateur=None):
    """Prépare les échéances dues des contrats sans écart. Renvoie (factures créées, alertes)."""
    creees, alertes = [], []
    for conditions, periodes, ecarts_ in a_facturer(jusquau):
        if ecarts_:
            detail = ", ".join(f"{l.libelle} : {_nb(q)} facturé(s), {_nb(r)} au parc" for l, q, r, _ in ecarts_)
            alertes.append(f"{conditions.contrat} : écart avec le parc ({detail}).")
            continue
        for debut, fin, fraction in periodes:
            try:
                creees.append(preparer_echeance(conditions, debut, fin, fraction, utilisateur))
            except ValidationError as e:
                alertes.append(f"{conditions.contrat} : {' '.join(e.messages)}")
                break
    return creees, alertes


def finaliser(facture):
    """Émettre sans relecture ? (échéance de contrat ou mensualité de devis)."""
    if facture.contrat_id and hasattr(facture.contrat, "conditions"):
        return facture.contrat.conditions.finaliser
    if facture.echeancier_id:
        return facture.echeancier.finaliser_mensualites
    return False


# --- Création depuis la commande ----------------------------------------------------------------

@transaction.atomic
def reprendre_commande(conditions, bon):
    """Copie les lignes mensuelles d'un bon de commande dans le contrat (dates communes au contrat).

    Refusé si le devis d'origine facture déjà ses mensualités par son échéancier (double facturation)."""
    if bon.client_id != conditions.contrat.client_id:
        raise ValidationError("Ce bon de commande est celui d'un autre client.")
    prop = bon.proposition
    echeancier = getattr(prop, "echeancier", None) if prop is not None else None
    if echeancier is not None and echeancier.actif and echeancier.mensuel_debut:
        raise ValidationError(f"Le devis {prop.numero} facture déjà ses mensualités par son échéancier : "
                              "les arrêter d'abord, sinon elles seraient facturées deux fois.")
    recurrentes = [l for l in bon.lignes.all() if l.recurrent]
    if not recurrentes:
        raise ValidationError("Ce bon de commande n'a pas de ligne mensuelle.")
    depart = conditions.lignes.count()
    creees = []
    for i, l in enumerate(recurrentes):
        quantite = l.quantite or Decimal("1")
        prix = l.prix_unitaire
        if l.remise:
            prix = arrondi(prix * (1 - Decimal(l.remise) / 100))
        creees.append(LigneContrat.objects.create(
            conditions=conditions, article=l.article, libelle=l.libelle[:250], description=l.description,
            quantite=quantite, prix_mensuel=prix,
            unite=l.prestation.get_unite_display() if l.prestation_id else "", ordre=depart + i))
    return creees


# --- Vie des lignes (comme les services d'un contrat Dolibarr) ----------------------------------

def _lignes_visees(conditions, ligne_pk):
    lignes = conditions.lignes.all()
    if ligne_pk:
        if not str(ligne_pk).isdigit():
            raise ValidationError("Ligne inconnue.")
        lignes = lignes.filter(pk=ligne_pk)
        if not lignes:
            raise ValidationError("Cette ligne n'appartient pas au contrat.")
    return list(lignes.prefetch_related("suspensions"))


def deja_facture_apres(contrat, jour):
    """Échéances déjà préparées qui couvrent des jours à partir de `jour` (à corriger par un avoir)."""
    return list(contrat.factures_psa.filter(genre=Facture.Genre.CONTRAT, periode_fin__gte=jour)
                .exclude(statut=Facture.Statut.ANNULEE).order_by("periode_debut"))


@transaction.atomic
def suspendre(conditions, jour, ligne_pk=None, motif="", utilisateur=None):
    """Met en pause une ligne (ou toutes les lignes en service) à partir de `jour`. Renvoie les lignes suspendues."""
    faites = []
    for l in _lignes_visees(conditions, ligne_pk):
        if l.statut(jour) != LigneContrat.Statut.EN_SERVICE:
            if ligne_pk:
                raise ValidationError(f"« {l} » n'est pas en service le {_date(jour)}.")
            continue
        if l.suspensions.filter(du__gt=jour).exists():
            raise ValidationError(f"« {l} » a déjà une suspension après le {_date(jour)}.")
        SuspensionLigne.objects.create(ligne=l, du=jour, motif=motif[:200], cree_par=utilisateur)
        faites.append(l)
    if not faites:
        raise ValidationError(f"Aucune ligne en service le {_date(jour)}.")
    return faites


@transaction.atomic
def reprendre(conditions, jour, ligne_pk=None):
    """Remet en service à partir de `jour` (inclus) les lignes suspendues. Renvoie les lignes reprises."""
    faites = []
    for l in _lignes_visees(conditions, ligne_pk):
        ouverte = l.suspensions.filter(au__isnull=True).first() or l.suspensions.filter(au__gte=jour).first()
        if ouverte is None:
            if ligne_pk:
                raise ValidationError(f"« {l} » n'est pas suspendue.")
            continue
        if jour <= ouverte.du:
            ouverte.delete()  # reprise avant même le début de la pause : la pause n'a pas lieu
        else:
            ouverte.au = jour - timedelta(days=1)
            ouverte.save(update_fields=["au"])
        faites.append(l)
    if not faites:
        raise ValidationError("Aucune ligne suspendue.")
    return faites


@transaction.atomic
def suspendre_contrat(contrat, jour, motif, utilisateur=None):
    """Met tout le contrat en pause à partir de `jour`. Le motif est obligatoire (impayés, fermeture…)."""
    motif = (motif or "").strip()
    if not motif:
        raise ValidationError(_("Indiquer pourquoi le contrat est suspendu."))
    if jour < contrat.debut:
        raise ValidationError(_("Le contrat n'a pas encore commencé à cette date (début le %(date)s).") % {"date": _date(contrat.debut)})
    if contrat.fin and contrat.fin < jour:
        raise ValidationError(_("Le contrat est déjà terminé à cette date (fin le %(date)s).") % {"date": _date(contrat.fin)})
    if any(s.au is None or s.au >= jour for s in contrat.suspensions.all()):
        raise ValidationError(_("Le contrat a déjà une suspension à cette date ou après."))
    return SuspensionContrat.objects.create(contrat=contrat, du=jour, motif=motif[:200], cree_par=utilisateur)


@transaction.atomic
def reprendre_contrat(contrat, jour):
    """Remet le contrat en service à partir de `jour` (inclus)."""
    s = contrat.suspensions.filter(au__isnull=True).first()
    if s is None:
        raise ValidationError(_("Ce contrat n'est pas suspendu."))
    if jour <= s.du:
        s.delete()  # reprise avant le début de la pause : elle n'a pas lieu
        return None
    s.au = jour - timedelta(days=1)
    s.save(update_fields=["au"])
    return s


@transaction.atomic
def fermer(conditions, jour, ligne_pk=None):
    """Ferme une ligne (ou toutes) : `jour` est son dernier jour facturé. Renvoie les lignes fermées."""
    faites = []
    for l in _lignes_visees(conditions, ligne_pk):
        if l.fin and l.fin <= jour:
            continue
        if l.debut and jour < l.debut:
            raise ValidationError(f"« {l} » ne peut pas fermer avant son ouverture ({_date(l.debut)}).")
        l.fin = jour
        l.save(update_fields=["fin"])
        l.suspensions.filter(au__isnull=True).update(au=jour)
        l.suspensions.filter(du__gt=jour).delete()
        faites.append(l)
    if not faites:
        raise ValidationError("Aucune ligne à fermer.")
    return faites


@transaction.atomic
def rouvrir(conditions, ligne_pk):
    """Rouvre une ligne fermée : elle suit de nouveau la fin du contrat."""
    if not ligne_pk:
        raise ValidationError("Choisir la ligne à rouvrir.")
    l = _lignes_visees(conditions, ligne_pk)[0]
    if not l.fin:
        raise ValidationError(f"« {l} » n'est pas fermée.")
    l.fin = None
    l.save(update_fields=["fin"])
    return l


def a_echeance(jours=90, jour=None):
    """Contrats dont la date limite de résiliation tombe dans les `jours` qui viennent."""
    if not contrats_actifs():
        return []
    jour = jour or timezone.localdate()
    resultat = []
    for c in ConditionsContrat.objects.select_related("contrat__client"):
        if c.contrat.fin and c.contrat.fin < jour:
            continue
        limite, fin = c.resiliation(jour)
        if c.reconduction_mensuelle and fin > c.fin_premier_engagement:
            continue  # sans engagement : résiliable tous les mois, rien à surveiller
        if jour <= limite <= jour + timedelta(days=jours):
            resultat.append((c, limite, fin))
    return sorted(resultat, key=lambda x: x[1])
