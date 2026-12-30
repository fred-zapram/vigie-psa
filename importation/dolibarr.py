"""Reprise des données d'un Dolibarr (option « reprise_dolibarr », commande dolibarr_reprendre).

À lancer une fois, au moment de quitter Dolibarr. Lit, sans jamais rien y écrire :

- les produits et services → catalogue des articles ;
- les tiers clients et prospects → clients, avec leur site principal ;
- les tiers fournisseurs → fournisseurs (Achats), et leurs prix d'achat par produit → prix
  fournisseurs des articles ;
- les contacts → contacts, rattachés à leur client ;
- les contrats → contrats, chaque ligne devenant une ligne du contrat reliée à son article du catalogue
  (prix ramené au mois, facturation laissée à l'arrêt) et un service couvert ;
- le parc, qui n'existe pas dans Dolibarr de base, depuis un CSV à part (voir CHAMPS_PARC).

Deux sources possibles : l'API REST de Dolibarr (lecture seule, clé d'un utilisateur Dolibarr)
ou un dossier de fichiers JSON au même format (produits.json, tiers.json, contacts.json,
contrats.json, prix_achat.json), que la commande sait produire avec --exporter pour garder une archive et
répéter les essais hors ligne.

Chaque objet repris est noté dans ObjetRepris (identifiant Dolibarr → objet du PSA) : relancer
la reprise ne crée aucun doublon, elle complète les fiches (ou les met à jour avec --mettre-a-jour).
Sans --appliquer, tout est fait dans une transaction annulée à la fin : le rapport est exact,
rien n'est écrit.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from django.db import transaction
from django.utils import timezone

from achats.models import ArticleFournisseur, Devise, Fournisseur
from catalogue.models import Article, PrixAchat
from clients.models import Client, Contact, Contrat, Site
from parc.models import Appareil, ServiceCouvert

from .champs import normaliser
from .models import ObjetRepris

OPTION = "reprise_dolibarr"
SOURCE = "dolibarr"
PAR_PAGE = 100
# Masque par défaut des codes clients de Dolibarr, identique à celui du PSA : ces codes sont gardés.
CODE_CLIENT = re.compile(r"^CU\d{4}-\d{4}$")
# Unité de durée d'un service Dolibarr (duration_unit) → unité du catalogue.
UNITES = {"h": "heure", "d": "jour", "m": "mois", "y": "an"}
RESSOURCES = {"produits": "products", "tiers": "thirdparties", "contacts": "contacts", "contrats": "contracts"}
# Prix d'achat : lus produit par produit (products/{id}/purchase_prices), chacun marqué de son
# « produit_id ». Dans un export, prix_achat.json.
PRIX_ACHAT = "prix_achat"
EXPORTEES = [*RESSOURCES, PRIX_ACHAT]


class ErreurDolibarr(Exception):
    pass


# --- Sources --------------------------------------------------------------------------------

class SourceApi:
    """API REST de Dolibarr (module « API REST » activé, clé d'API d'un utilisateur en lecture)."""

    def __init__(self, url, cle, ouvrir=None, timeout=60):
        url = url.rstrip("/")
        if not url.endswith("/api/index.php"):
            url += "/api/index.php"
        if not url.startswith("https://") and not url.startswith("http://localhost"):
            raise ErreurDolibarr("L'adresse de Dolibarr doit être en https://.")
        if not cle:
            raise ErreurDolibarr("Clé d'API Dolibarr absente (secret PSA_DOLIBARR_CLE_API).")
        self.racine, self.cle, self.timeout = url, cle, timeout
        self._ouvrir = ouvrir or urllib.request.urlopen
        self._lus = {}

    def _get(self, chemin, params):
        url = f"{self.racine}/{chemin}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"DOLAPIKEY": self.cle, "Accept": "application/json"})
        try:
            with self._ouvrir(req, timeout=self.timeout) as reponse:
                return json.loads(reponse.read().decode("utf-8") or "[]")
        except urllib.error.HTTPError as e:
            if e.code == 404:  # Dolibarr répond 404 quand la page demandée est vide
                return []
            if e.code in (401, 403):
                raise ErreurDolibarr(f"Dolibarr refuse la clé d'API ({e.code}).") from e
            raise ErreurDolibarr(f"Dolibarr répond {e.code} sur {chemin}.") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise ErreurDolibarr(f"Dolibarr injoignable : {getattr(e, 'reason', e)}.") from e
        except json.JSONDecodeError as e:
            raise ErreurDolibarr(f"Réponse illisible de Dolibarr sur {chemin}.") from e

    def lister(self, ressource):
        if ressource not in self._lus:
            self._lus[ressource] = self._prix_achat() if ressource == PRIX_ACHAT else self._pages(ressource)
        return self._lus[ressource]

    def _prix_achat(self):
        tout = []
        for produit in self.lister("produits"):
            ident = produit.get("id")
            if ident in (None, ""):
                continue
            lot = self._get(f"products/{int(ident)}/purchase_prices", {})
            if isinstance(lot, dict):  # certaines versions renvoient un objet indexé
                lot = list(lot.values())
            if not isinstance(lot, list):
                raise ErreurDolibarr(f"Réponse inattendue de Dolibarr sur les prix d'achat du produit {ident}.")
            tout.extend(dict(prix, produit_id=str(ident)) for prix in lot if isinstance(prix, dict))
        return tout

    def _pages(self, ressource):
        chemin, page, tout = RESSOURCES[ressource], 0, []
        while True:
            lot = self._get(chemin, {"sortfield": "t.rowid", "sortorder": "ASC", "limit": PAR_PAGE, "page": page})
            if not isinstance(lot, list):
                raise ErreurDolibarr(f"Réponse inattendue de Dolibarr sur {chemin}.")
            tout.extend(lot)
            if len(lot) < PAR_PAGE:
                return tout
            page += 1


class SourceDossier:
    """Fichiers <ressource>.json d'un export (--exporter) ; un fichier absent vaut une liste vide."""

    def __init__(self, dossier):
        self.dossier = Path(dossier)
        if not self.dossier.is_dir():
            raise ErreurDolibarr(f"Dossier {dossier} introuvable.")

    def lister(self, ressource):
        fichier = self.dossier / f"{ressource}.json"
        if not fichier.exists():
            return []
        try:
            donnees = json.loads(fichier.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise ErreurDolibarr(f"{fichier} illisible : {e}.") from e
        if not isinstance(donnees, list):
            raise ErreurDolibarr(f"{fichier} : une liste JSON est attendue.")
        return donnees


def exporter(source, dossier):
    """Copie brute de chaque ressource dans <dossier>/<ressource>.json ; renvoie {ressource: nombre}."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    comptes = {}
    for ressource in EXPORTEES:
        donnees = source.lister(ressource)
        (dossier / f"{ressource}.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
        comptes[ressource] = len(donnees)
    return comptes


# --- Conversions ------------------------------------------------------------------------------

def _t(obj, *cles):
    """Premier texte non vide parmi les clés (Dolibarr renvoie souvent null ou "")."""
    for cle in cles:
        v = obj.get(cle)
        if v not in (None, "") and not isinstance(v, (dict, list)):
            return str(v).strip()
    return ""


def _entier(v, defaut=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return defaut


def _date(v):
    """Horodatage Unix (forme habituelle de l'API) ou date AAAA-MM-JJ → date, sinon None."""
    if v in (None, "", 0, "0"):
        return None
    texte = str(v).strip()
    if texte.lstrip("-").isdigit():
        return datetime.fromtimestamp(int(texte), tz=timezone.get_current_timezone()).date()
    try:
        return date.fromisoformat(texte[:10])
    except ValueError:
        return None


def _decimal(v):
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if d.is_finite() else None


def _email(v):
    v = (v or "").strip().lower()
    if not v:
        return ""
    try:
        validate_email(v)
    except ValidationError:
        return ""
    return v


def _coupe(modele, champ, valeur):
    longueur = modele._meta.get_field(champ).max_length
    return valeur[:longueur] if longueur else valeur


def _sans_html(texte):
    texte = re.sub(r"<br\s*/?>|</p>", "\n", texte or "", flags=re.I)
    return re.sub(r"<[^>]+>", "", texte).replace("&nbsp;", " ").replace("&amp;", "&").strip()


# Types de tiers de Dolibarr (dictionnaire c_typent) → type de client du PSA.
CATEGORIES = {"TE_STARTUP": "tpe", "TE_SMALL": "tpe", "TE_MEDIUM": "pme", "TE_LARGE": "pme",
              "TE_GROUP": "pme", "TE_ADMIN": "collectivite", "TE_PRIVATE": "particulier",
              "TE_ASSO": "association", "TE_ASSOCIATION": "association"}


def valeurs_client(tiers):
    """Champs Client et Site d'un tiers Dolibarr."""
    nature = _entier(tiers.get("client"))
    statut = "client" if nature in (1, 3) else "prospect"
    if _entier(tiers.get("status"), 1) == 0:
        statut = "archive"  # tiers clos
    categorie = CATEGORIES.get(_t(tiers, "typent_code"), "")
    siren = re.sub(r"\D", "", _t(tiers, "idprof1")) or re.sub(r"\D", "", _t(tiers, "idprof2"))[:9]
    if len(siren) != 9 or categorie == "particulier":
        siren = ""
    notes = "\n\n".join(t for t in (_sans_html(_t(tiers, "note_public")), _t(tiers, "url")) if t)
    client = {
        "nom": _coupe(Client, "nom", _t(tiers, "name", "nom") or f"Tiers {tiers.get('id')}"),
        "categorie": categorie,
        "statut": statut,
        "reference_externe": _coupe(Client, "reference_externe",
                                    _t(tiers, "code_client") or f"DOLI-{tiers.get('id')}"),
        "siren": siren,
        "email": _email(_t(tiers, "email")),
        "telephone": _coupe(Client, "telephone", _t(tiers, "phone")),
        "notes": notes,
        "note_privee": _sans_html(_t(tiers, "note_private")),
    }
    site = {"adresse": _coupe(Site, "adresse", _t(tiers, "address").replace("\n", ", ")),
            "code_postal": _coupe(Site, "code_postal", _t(tiers, "zip")),
            "commune": _coupe(Site, "commune", _t(tiers, "town"))}
    return client, {k: v for k, v in site.items() if v}


def _url(v):
    v = (v or "").strip()
    if v and not re.match(r"^https?://", v, re.I):
        v = f"https://{v}"
    try:
        URLValidator()(v)
    except ValidationError:
        return ""
    return v


def valeurs_fournisseur(tiers):
    """Champs Fournisseur (Achats) d'un tiers fournisseur Dolibarr."""
    siren = re.sub(r"\D", "", _t(tiers, "idprof1")) or re.sub(r"\D", "", _t(tiers, "idprof2"))[:9]
    ville = " ".join(t for t in (_t(tiers, "zip"), _t(tiers, "town")) if t)
    adresse = "\n".join(t for t in (_t(tiers, "address"), ville) if t)
    code = _t(tiers, "code_fournisseur")
    notes = "\n\n".join(t for t in (_sans_html(_t(tiers, "note_public")), _sans_html(_t(tiers, "note_private")),
                                     f"Code fournisseur Dolibarr : {code}" if code else "") if t)
    devise = _t(tiers, "multicurrency_code").upper()
    return {"nom": _coupe(Fournisseur, "nom", _t(tiers, "name", "nom") or f"Tiers {tiers.get('id')}"),
            "siren": siren if len(siren) == 9 else "",
            "tva_intracom": _coupe(Fournisseur, "tva_intracom", re.sub(r"\s", "", _t(tiers, "tva_intra")).upper()),
            "email": _email(_t(tiers, "email")),
            "telephone": _coupe(Fournisseur, "telephone", _t(tiers, "phone")),
            "site_web": _url(_t(tiers, "url")),
            "adresse": adresse,
            "devise": devise if devise in Devise.values else "",
            "notes": notes,
            "actif": _entier(tiers.get("status"), 1) == 1}


def valeurs_prix_achat(prix):
    """(identifiant du produit, du tiers fournisseur, référence, prix unitaire HT, quantité minimale,
    favori) d'un prix d'achat Dolibarr ; prix None s'il est illisible."""
    quantite = _decimal(prix.get("fourn_qty") or prix.get("quantity")) or Decimal(1)
    unitaire = _decimal(prix.get("fourn_unitprice") or prix.get("unitprice"))
    if unitaire is None:
        total = _decimal(prix.get("fourn_price") or prix.get("price"))
        unitaire = (total / quantite).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if total is not None and quantite else None
    return (_t(prix, "produit_id", "fk_product"),
            _t(prix, "fourn_id", "fourn_socid", "fk_soc", "socid"),
            _coupe(ArticleFournisseur, "reference", _t(prix, "ref_supplier", "fourn_ref", "ref_fourn")),
            unitaire, quantite,
            _t(prix, "supplier_reputation", "fourn_reputation").upper() == "FAVORITE")


def valeurs_contact(contact):
    nom, prenom = _t(contact, "lastname"), _t(contact, "firstname")
    if not nom:
        nom, prenom = prenom, ""
    return {"nom": _coupe(Contact, "nom", nom), "prenom": _coupe(Contact, "prenom", prenom),
            "role": _coupe(Contact, "role", _t(contact, "poste")),
            "email": _email(_t(contact, "email")),
            "telephone": _coupe(Contact, "telephone", _t(contact, "phone_pro", "phone_perso")),
            "mobile": _coupe(Contact, "mobile", _t(contact, "phone_mobile"))}


def valeurs_article(produit):
    service = _entier(produit.get("type")) == 1
    prix = _decimal(produit.get("price"))
    tva = _decimal(produit.get("tva_tx"))
    ean = re.sub(r"\D", "", _t(produit, "barcode"))
    return {"type": "service" if service else "produit",
            "reference": _coupe(Article, "reference", _t(produit, "ref")),
            "libelle": _coupe(Article, "libelle", _t(produit, "label") or _t(produit, "ref")),
            "description": _sans_html(_t(produit, "description")),
            "ean": ean if len(ean) in (8, 12, 13, 14) else "",
            "prix_achat_ht": _decimal(produit.get("cost_price")) or _decimal(produit.get("pmp")) or None,
            "prix_vente_ht": prix,
            "taux_tva": Decimal("20.00") if tva is None else tva,
            "unite": UNITES.get(_t(produit, "duration_unit").lower(), "piece") if service else "piece",
            "actif": _entier(produit.get("status"), 1) == 1}


def _debut_ligne(l):
    return _date(l.get("date_start") or l.get("date_ouverture_prevue") or l.get("date_start_real")
                 or l.get("date_ouverture"))


def _fin_ligne(l):
    """Fin prévue de la période en cours de la ligne (date_end, anciennement date_fin_validite)."""
    return _date(l.get("date_end") or l.get("date_fin_validite"))


def _cloture_ligne(l):
    return _date(l.get("date_end_real") or l.get("date_cloture")) or _fin_ligne(l)


def _close(l):
    return _entier(l.get("statut")) == 5


def _mois(debut, fin):
    """Nombre de mois d'une période (01/12 → 31/12 : 1 ; 27/02 → 26/02 suivant : 12), au moins 1."""
    if not (debut and fin) or fin < debut:
        return None
    return max(1, round(((fin - debut).days + 1) / 30.44))


def mois_duree(produit):
    """Durée d'un service Dolibarr en mois (duration_value + duration_unit), None si inconnue."""
    valeur, unite = _entier(produit.get("duration_value")), _t(produit, "duration_unit").lower()
    if valeur <= 0:
        return None
    return {"m": valeur, "y": 12 * valeur}.get(unite)


def valeurs_contrat(contrat, type_contrat):
    """Champs Contrat d'un contrat Dolibarr, et ses lignes (libellé, quantité) pour les services couverts.

    Début : la date initiale du contrat, ou une date de début de ligne plus ancienne.
    Fin : vide tant qu'une ligne n'est pas clôturée (un contrat Dolibarr n'a pas de fin : ses lignes
    se renouvellent, et leur « fin prévue » n'est que celle de la période en cours) ; contrat dont
    toutes les lignes sont clôturées : la dernière clôture.
    Montant HT : somme des lignes encore ouvertes (Dolibarr ne dit pas sur quelle période).
    """
    lignes = [l for l in contrat.get("lines") or [] if isinstance(l, dict)]
    debuts = [d for l in lignes for d in [_debut_ligne(l)] if d]
    initiale = _date(contrat.get("date_contrat") or contrat.get("date_creation"))
    debut = min([*debuts, initiale] if initiale else debuts) if (debuts or initiale) else None
    fin = None
    if lignes and all(_close(l) for l in lignes):
        clotures = [_cloture_ligne(l) for l in lignes]
        fin = max(clotures) if all(clotures) else None
    ouvertes = [l for l in lignes if not _close(l)]
    montant = sum((_decimal(l.get("total_ht")) or Decimal(0)) for l in ouvertes) if ouvertes else None
    services = []
    for l in lignes:
        libelle = _libelle_ligne(l)
        if libelle:
            services.append((_coupe(ServiceCouvert, "libelle", libelle),
                             max(1, int(_decimal(l.get("qty")) or 1)),
                             _coupe(ServiceCouvert, "notes", _t(l, "product_ref"))))
    intitule = " · ".join(t for t in (_t(contrat, "ref"), _t(contrat, "ref_customer")) if t)
    return {"type": type_contrat, "intitule": _coupe(Contrat, "intitule", intitule), "debut": debut, "fin": fin,
            "montant_ht": montant or None}, services


def dates_anterieures(contrat):
    """(début, fin) qu'une reprise d'avant la 2.4.1 donnait au contrat : plus ancien début de ligne,
    et dernière fin prévue dès que toutes les lignes en avaient une."""
    lignes = [l for l in contrat.get("lines") or [] if isinstance(l, dict)]
    debuts = [d for l in lignes for d in [_date(l.get("date_start") or l.get("date_ouverture")
                                                 or l.get("date_ouverture_prevue"))] if d]
    fins = [_date(l.get("date_end") or l.get("date_fin_validite") or l.get("date_cloture")) for l in lignes]
    debut = min(debuts) if debuts else _date(contrat.get("date_contrat") or contrat.get("date_creation"))
    return debut, (max(fins) if fins and all(fins) else None)


def _libelle_ligne(l):
    return _t(l, "product_label", "label", "libelle") or _sans_html(_t(l, "description")).split("\n")[0]


PERIODICITES = (1, 3, 6, 12)


def lignes_contrat(contrat, mois_produits=None):
    """Lignes d'un contrat Dolibarr pour les conditions du contrat (LigneContrat), et les valeurs des
    conditions : périodicité, début de la facturation, engagement.

    Dolibarr donne le prix unitaire (subprice) de la période d'une ligne : un mois pour un service
    mensuel (01/12 → 31/12), un an pour un forfait annuel (27/02 → 26/02). Le PSA tient des prix
    mensuels : le prix est divisé par le nombre de mois de la période (à défaut, la durée du service
    dans le catalogue Dolibarr, sinon un mois). La périodicité est celle de la plupart des lignes ouvertes.
    Chaque ligne garde l'identifiant de son produit Dolibarr (fk_product) et sa référence pour retrouver
    l'article du catalogue.
    """
    mois_produits = mois_produits or {}
    debut_contrat = valeurs_contrat(contrat, "")[0]["debut"]
    lignes = [l for l in contrat.get("lines") or [] if isinstance(l, dict)]

    def produit_de(l):
        p = str(l.get("fk_product") or "").strip()
        return "" if p == "0" else p

    # Les dates d'une ligne ouverte bornent sa période de facturation ; celles d'une ligne clôturée
    # couvrent toute sa vie : sa période se déduit du service, ou de celle des autres lignes.
    options = contrat.get("array_options") if isinstance(contrat.get("array_options"), dict) else {}
    # Avec Contrat Plus, le prix d'une ligne vaut pour une échéance de facturation (le montant des
    # services du contrat est la somme des prix × quantités) : la fréquence l'emporte sur les dates
    # des lignes, qui peuvent couvrir deux ans d'un contrat facturé chaque année.
    frequence = _frequence(options.get("options_frequency_billing"))
    periodes = [frequence or _mois(_debut_ligne(l), _fin_ligne(l)) or mois_produits.get(produit_de(l)) or 1
                for l in lignes if not _close(l)]
    if frequence:
        periodicite = frequence  # fréquence de facturation de Contrat Plus
    elif periodes:
        courante = max(set(periodes), key=periodes.count)
        periodicite = min(PERIODICITES, key=lambda p: abs(p - courante))
    else:
        periodicite = 1
    resultat, en_cours = [], []
    for ordre, l in enumerate(lignes):
        libelle = _libelle_ligne(l) or _t(l, "product_ref")
        if not libelle:
            continue
        if frequence:
            mois = frequence
        elif _close(l):
            mois = mois_produits.get(produit_de(l)) or periodicite
        else:
            mois = _mois(_debut_ligne(l), _fin_ligne(l)) or mois_produits.get(produit_de(l)) or 1
        if not _close(l) and _debut_ligne(l):
            en_cours.append(_debut_ligne(l))
        qte = _decimal(l.get("qty")) or Decimal(1)
        prix = _decimal(l.get("subprice") if l.get("subprice") not in (None, "") else l.get("price_ht"))
        if prix is None:
            prix = (_decimal(l.get("total_ht")) or Decimal(0)) / qte
        resultat.append({
            "id": str(l.get("id") or l.get("rowid") or "").strip(),
            "produit": produit_de(l),
            "reference": _t(l, "product_ref"),
            "libelle": libelle[:250],
            "quantite": qte,
            "prix_mensuel": (prix / mois).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "remise": _decimal(l.get("remise_percent")) or Decimal(0),
            # La ligne suit les dates du contrat ; une ligne clôturée s'arrête à sa date de clôture.
            "fin": _cloture_ligne(l) if _close(l) else None,
            "ordre": ordre,
        })
    # Début de la période en cours des lignes ouvertes : premier jour pas encore facturé par Dolibarr.
    # Prochaine facture de Contrat Plus, sinon début de la période en cours des lignes ouvertes :
    # premier jour que Dolibarr n'a pas encore facturé.
    facturation_debut = _date(options.get("options_date_next_bill")) or (min(en_cours) if en_cours else None)
    if not (facturation_debut and debut_contrat and facturation_debut > debut_contrat):
        facturation_debut = None
    # Engagement des lignes ouvertes (Contrat Plus : durée en mois, date de fin d'engagement).
    ouvertes = [l for l in lignes if not _close(l)]
    lopts = [l.get("array_options") for l in ouvertes if isinstance(l.get("array_options"), dict)]
    # La durée (options_serv_duree) est un code de liste (1 pour « 12 mois ») : l'engagement se
    # déduit des dates d'activation et de fin d'engagement.
    durees = [m for o in lopts for m in [_mois(_date(o.get("options_serv_date_start")),
                                               _date(o.get("options_serv_date_end")))] if m]
    fins = [d for o in lopts for d in [_date(o.get("options_serv_date_end"))] if d]
    conditions = {"periodicite": periodicite, "facturation_debut": facturation_debut,
                  "engagement_mois": max(set(durees), key=durees.count) if durees else 0,
                  "renouvellement_le": max(fins) if fins else None}
    return resultat, conditions


def _frequence(valeur):
    """Fréquence de facturation de Contrat Plus (sa clé 4, 5, 6, 7 ou son libellé) → mois."""
    texte = normaliser(str(valeur or ""))
    if not texte:
        return None
    if texte.isdigit():
        # Clés de la liste de Contrat Plus, vérifiées sur les dates des lignes des contrats d'un prestataire
        # (0 : non renseignée).
        return {4: 1, 5: 3, 6: 6, 7: 12}.get(int(texte))
    for debut, mois in (("mens", 1), ("month", 1), ("trim", 3), ("quart", 3), ("sem", 6), ("ann", 12),
                        ("year", 12), ("an", 12)):
        if texte.startswith(debut):
            return mois
    return None


# --- Parc (CSV) -------------------------------------------------------------------------------

# Colonnes reconnues du CSV de parc (en-têtes normalisés) → champ d'Appareil. La colonne « tiers »
# donne l'identifiant Dolibarr du tiers, ou à défaut son code client Dolibarr.
CHAMPS_PARC = {"tiers": "tiers", "id tiers": "tiers", "socid": "tiers", "code client": "tiers", "client": "tiers",
               "type": "type", "nom": "nom", "modele": "modele", "numero de serie": "numero_serie",
               "n de serie": "numero_serie", "serie": "numero_serie", "serial": "numero_serie",
               "systeme": "systeme", "os": "systeme", "utilisateur": "utilisateur", "notes": "notes",
               "note": "notes"}
TYPES_APPAREIL = {normaliser(v): k for k, v in Appareil.Type.choices} | {
    k: k for k in Appareil.Type.values} | {"pc": "ordinateur", "portable": "ordinateur", "mac": "ordinateur",
                                           "telephone": "mobile", "smartphone": "mobile", "iphone": "mobile",
                                           "ipad": "tablette", "switch": "reseau", "routeur": "reseau",
                                           "borne wifi": "reseau", "firewall": "reseau", "nas": "serveur"}


def lire_parc(contenu):
    """Octets du CSV → [(n° de ligne, {champ: valeur})]."""
    from .moteur import lire_csv
    entetes, lignes, _, _ = lire_csv(contenu)
    colonnes = {i: CHAMPS_PARC[normaliser(e)] for i, e in enumerate(entetes) if normaliser(e) in CHAMPS_PARC}
    if "tiers" not in colonnes.values():
        raise ErreurDolibarr("CSV du parc : colonne « tiers » (identifiant ou code client Dolibarr) absente.")
    return [(n, {colonnes[i]: v for i, v in enumerate(valeurs) if i in colonnes and v}) for n, valeurs in lignes]


# --- Reprise ------------------------------------------------------------------------------------

@dataclass
class Rapport:
    comptes: dict = field(default_factory=dict)
    messages: list = field(default_factory=list)
    lignes: list = field(default_factory=list)  # (ressource, identifiant Dolibarr, action, objet, message)

    def compter(self, ressource, action, ident="", objet="", message=""):
        self.comptes.setdefault(ressource, {"crees": 0, "completes": 0, "inchanges": 0, "ignores": 0, "erreurs": 0})
        self.comptes[ressource][action] += 1
        self.lignes.append((ressource, str(ident), action, str(objet), message))
        if message:
            self.messages.append(f"{ressource} {ident} : {message}")

    def noter(self, ressource, ident, message, action="ignores"):
        self.compter(ressource, action, ident, message=message)

    def csv(self):
        """Rapport détaillé, une ligne par objet, à relire dans un tableur."""
        import csv
        import io
        sortie = io.StringIO()
        ecrivain = csv.writer(sortie, delimiter=";")
        ecrivain.writerow(["ressource", "identifiant Dolibarr", "action", "objet du PSA", "message"])
        ecrivain.writerows(self.lignes)
        return "\ufeff" + sortie.getvalue()


def _repris(type_, ident):
    lien = ObjetRepris.objects.filter(source=SOURCE, type=type_, id_externe=str(ident)).first()
    return lien.objet_id if lien else None


def _noter_repris(type_, ident, obj):
    ObjetRepris.objects.update_or_create(source=SOURCE, type=type_, id_externe=str(ident),
                                         defaults={"objet_id": obj.pk})


def _affecter(obj, valeurs, mettre_a_jour):
    """Remplit les champs vides (ou tous avec mettre_a_jour) ; True si quelque chose change."""
    modifie = False
    for champ, valeur in valeurs.items():
        if valeur in ("", None):
            continue
        actuel = getattr(obj, champ)
        if actuel not in ("", None) and not mettre_a_jour:
            continue
        if actuel != valeur:
            setattr(obj, champ, valeur)
            modifie = True
    return modifie


class Reprise:
    def __init__(self, source, mettre_a_jour=False, type_contrat=Contrat.Type.MAINTENANCE, prospects=True,
                 nouveaux_codes=False):
        self.source, self.maj, self.type_contrat, self.prospects = source, mettre_a_jour, type_contrat, prospects
        self.nouveaux_codes = nouveaux_codes
        self.rapport = Rapport()
        self.clients = {}  # identifiant Dolibarr du tiers → Client
        self.fournisseurs = {}  # identifiant Dolibarr du tiers → Fournisseur
        self.codes = {}    # code client Dolibarr → Client
        self.mois_produits = {}  # identifiant Dolibarr du produit → durée du service en mois

    def lancer(self, appliquer=False, parc=None):
        """Toute la reprise dans une transaction, annulée si appliquer est faux."""
        with transaction.atomic():
            point = transaction.savepoint()
            self.produits()
            self.tiers()
            self.prix_achat()
            self.contacts()
            self.contrats()
            if parc is not None:
                self.parc(parc)
            if not appliquer:
                transaction.savepoint_rollback(point)
        return self.rapport

    def _une(self, ressource, ident, fonction, *args):
        """Écrit un objet dans son propre point de reprise : une fiche fautive n'arrête pas les autres."""
        try:
            with transaction.atomic():
                return fonction(*args)
        except ValidationError as e:
            self.rapport.noter(ressource, ident, " ".join(e.messages), "erreurs")
        except Exception as e:  # noqa: BLE001 : on note et on continue
            self.rapport.noter(ressource, ident, f"écriture impossible ({e.__class__.__name__} : {e})", "erreurs")
        return None

    # Produits et services
    def produits(self):
        for produit in self.source.lister("produits"):
            ident = produit.get("id")
            mois = mois_duree(produit)
            if mois:
                self.mois_produits[str(ident)] = mois
            self._une("produits", ident, self._produit, ident, produit)

    def _produit(self, ident, produit):
        v = valeurs_article(produit)
        pk = _repris("produit", ident)
        article = Article.objects.filter(pk=pk).first() if pk else None
        if article is None and v["reference"]:
            article = Article.objects.filter(reference=v["reference"]).first()
        if article is None:
            article = Article.objects.create(**v)
            self.rapport.compter("produits", "crees", ident, article)
        else:
            v.pop("reference")
            v.pop("actif")
            if _affecter(article, v, self.maj):
                article.save()
                self.rapport.compter("produits", "completes", ident, article)
            else:
                self.rapport.compter("produits", "inchanges", ident, article)
        _noter_repris("produit", ident, article)

    # Tiers → clients
    def tiers(self):
        for tiers in self.source.lister("tiers"):
            ident = tiers.get("id")
            nature = _entier(tiers.get("client"))
            if _entier(tiers.get("fournisseur")) == 1:
                fournisseur = self._une("fournisseurs", ident, self._fournisseur, ident, tiers)
                if fournisseur:
                    self.fournisseurs[str(ident)] = fournisseur
                if nature == 0:
                    self.rapport.compter("tiers", "ignores", ident, _t(tiers, "name"),
                                         "fournisseur seul, repris dans Achats › Fournisseurs")
                    continue
            if nature == 0 or (nature == 2 and not self.prospects):
                self.rapport.compter("tiers", "ignores", ident, _t(tiers, "name"),
                                     "ni client ni fournisseur" if nature == 0 else "prospect écarté")
                continue
            client = self._une("tiers", ident, self._tiers, ident, tiers)
            if client:
                self.clients[str(ident)] = client
                if _t(tiers, "code_client"):
                    self.codes[normaliser(_t(tiers, "code_client"))] = client

    def _client_existant(self, v):
        """Fiche déjà saisie dans le PSA (ancien numéro, SIREN, puis nom), jamais une fiche déjà
        reprise d'un autre tiers : deux homonymes dans Dolibarr restent deux clients."""
        deja = ObjetRepris.objects.filter(source=SOURCE, type="tiers").values("objet_id")
        libres = Client.objects.exclude(pk__in=deja)
        for filtre in ({"reference_externe": v["reference_externe"]}, {"siren": v["siren"]}, {"nom__iexact": v["nom"]}):
            if all(filtre.values()):
                c = libres.filter(**filtre).first()
                if c:
                    return c
        return None

    def _tiers(self, ident, tiers):
        v, site_v = valeurs_client(tiers)
        pk = _repris("tiers", ident)
        client = Client.objects.filter(pk=pk).first() if pk else None
        client = client or self._client_existant(v)
        if client is None:
            client = Client(**v)
            message = ""
            code = _t(tiers, "code_client")
            if CODE_CLIENT.match(code) and not self.nouveaux_codes:
                if Client.objects.filter(code_client=code).exists():
                    message = f"code {code} déjà pris dans le PSA, nouveau code attribué"
                else:
                    client.code_client = code  # gardé tel quel (dossiers Nextcloud, documents déjà émis)
            elif code and not self.nouveaux_codes:
                message = f"code {code} hors format CUAAMM-XXXX, nouveau code attribué"
            client.clean()
            client.save()
            self.rapport.compter("tiers", "crees", ident, f"{client.code_client} {client.nom}", message)
        else:
            if v["notes"] and client.notes and v["notes"] in client.notes:
                v.pop("notes")
            if _affecter(client, v, self.maj):
                client.clean()
                client.save()
                self.rapport.compter("tiers", "completes", ident, f"{client.code_client} {client.nom}")
            else:
                self.rapport.compter("tiers", "inchanges", ident, f"{client.code_client} {client.nom}")
        if site_v:
            site = client.sites.first()
            if site is None:
                Site.objects.create(client=client, nom="Siège" if client.siren else "Principal", **site_v)
            elif _affecter(site, site_v, self.maj):
                site.save()
        _noter_repris("tiers", ident, client)
        return client

    # Tiers fournisseurs → fournisseurs
    def _fournisseur(self, ident, tiers):
        v = valeurs_fournisseur(tiers)
        pk = _repris("fournisseur", ident)
        fournisseur = Fournisseur.objects.filter(pk=pk).first() if pk else None
        if fournisseur is None:
            deja = ObjetRepris.objects.filter(source=SOURCE, type="fournisseur").values("objet_id")
            libres = Fournisseur.objects.exclude(pk__in=deja)
            if v["siren"]:
                fournisseur = libres.filter(siren=v["siren"]).first()
            fournisseur = fournisseur or libres.filter(nom__iexact=v["nom"]).first()
        if fournisseur is None:
            message = ""
            if Fournisseur.objects.filter(nom__iexact=v["nom"]).exists():  # homonyme déjà repris
                v["nom"] = _coupe(Fournisseur, "nom", f"{v['nom']} ({ident})")
                message = "nom déjà pris, identifiant Dolibarr ajouté au nom"
            if not v["devise"]:
                v.pop("devise")
            fournisseur = Fournisseur(**v)
            fournisseur.full_clean()
            fournisseur.save()
            self.rapport.compter("fournisseurs", "crees", ident, fournisseur, message)
        else:
            v.pop("nom")
            v.pop("actif")
            v.pop("devise")
            if v["notes"] and fournisseur.notes and v["notes"] in fournisseur.notes:
                v.pop("notes")
            if _affecter(fournisseur, v, self.maj):
                fournisseur.full_clean()
                fournisseur.save()
                self.rapport.compter("fournisseurs", "completes", ident, fournisseur)
            else:
                self.rapport.compter("fournisseurs", "inchanges", ident, fournisseur)
        _noter_repris("fournisseur", ident, fournisseur)
        return fournisseur

    def _fournisseur_de(self, socid):
        if str(socid) in self.fournisseurs:
            return self.fournisseurs[str(socid)]
        pk = _repris("fournisseur", socid)
        return Fournisseur.objects.filter(pk=pk).first() if pk else None

    # Prix d'achat → prix fournisseurs des articles
    def prix_achat(self):
        retenus = {}  # (produit, fournisseur) → prix à la plus petite quantité
        for prix in self.source.lister(PRIX_ACHAT):
            produit, socid, reference, unitaire, quantite, favori = valeurs_prix_achat(prix)
            ident = _t(prix, "product_fourn_price_id", "id") or f"{produit}-{socid}"
            if not produit or not socid or unitaire is None:
                self.rapport.noter("prix d'achat", ident, "produit, fournisseur ou prix manquant, ignoré")
                continue
            # Le PSA garde un prix par article et par fournisseur : celui du plus petit palier.
            cle = (produit, socid)
            if cle in retenus:
                ecarte = (ident, quantite) if retenus[cle][3] <= quantite else (retenus[cle][0], retenus[cle][3])
                self.rapport.noter("prix d'achat", ecarte[0], f"palier de {ecarte[1].normalize():f} unités non repris "
                                                             "(un seul prix par fournisseur : le plus petit palier)")
                if ecarte[0] == ident:
                    continue
            retenus[cle] = (ident, reference, unitaire, quantite, favori)
        par_produit = {}
        for produit, _socid in retenus:
            par_produit[produit] = par_produit.get(produit, 0) + 1
        for (produit, socid), (ident, reference, unitaire, _quantite, favori) in retenus.items():
            pk = _repris("produit", produit)
            article = Article.objects.filter(pk=pk).first() if pk else None
            fournisseur = self._fournisseur_de(socid)
            if article is None or fournisseur is None:
                self.rapport.noter("prix d'achat", ident, "produit ou fournisseur non repris, ignoré")
                continue
            principal = favori or par_produit[produit] == 1
            self._une("prix d'achat", ident, self._prix, ident, article, fournisseur, reference, unitaire, principal)

    def _prix(self, ident, article, fournisseur, reference, unitaire, principal):
        tarif = ArticleFournisseur.objects.filter(article=article, fournisseur=fournisseur).first()
        objet = f"{article.reference or article.libelle} · {fournisseur}"
        if tarif is None:
            if principal:
                principal = not article.tarifs_fournisseurs.filter(principal=True).exists()
            tarif = ArticleFournisseur(article=article, fournisseur=fournisseur, reference=reference,
                                       prix_achat=unitaire, principal=principal)
            if fournisseur.devise:
                tarif.devise = fournisseur.devise
            tarif._source_prix = PrixAchat.Source.IMPORT
            tarif.save()
            self.rapport.compter("prix d'achat", "crees", ident, objet)
        elif _affecter(tarif, {"reference": reference, "prix_achat": unitaire}, self.maj):
            tarif._source_prix = PrixAchat.Source.IMPORT
            tarif.save()
            self.rapport.compter("prix d'achat", "completes", ident, objet)
        else:
            self.rapport.compter("prix d'achat", "inchanges", ident, objet)

    def _client_de(self, socid):
        if str(socid) in self.clients:
            return self.clients[str(socid)]
        pk = _repris("tiers", socid)
        return Client.objects.filter(pk=pk).first() if pk else None

    # Contacts
    def contacts(self):
        for contact in self.source.lister("contacts"):
            ident = contact.get("id")
            client = self._client_de(contact.get("socid")) if contact.get("socid") else None
            if client is None:
                self.rapport.noter("contacts", ident, "aucun client repris pour ce contact, ignoré")
                continue
            v = valeurs_contact(contact)
            if not v["nom"]:
                self.rapport.noter("contacts", ident, "sans nom, ignoré")
                continue
            self._une("contacts", ident, self._contact, ident, contact, client, v)

    def _contact(self, ident, contact, client, v):
        pk = _repris("contact", ident)
        existant = Contact.objects.filter(pk=pk).first() if pk else None
        if existant is None:
            for c in client.contacts.all():
                if (v["email"] and c.email.lower() == v["email"]) or (
                        normaliser(c.nom) == normaliser(v["nom"]) and normaliser(c.prenom) == normaliser(v["prenom"])):
                    existant = c
                    break
        if existant is None:
            existant = Contact.objects.create(**v)
            self.rapport.compter("contacts", "crees", ident, f"{existant} ({client.code_client})")
        elif _affecter(existant, v, self.maj):
            existant.save()
            self.rapport.compter("contacts", "completes", ident, f"{existant} ({client.code_client})")
        else:
            self.rapport.compter("contacts", "inchanges", ident, f"{existant} ({client.code_client})")
        existant.clients.add(client)
        if _entier(contact.get("statut"), 1) == 0 and existant.parti_le is None:
            existant.parti_le = timezone.now()  # contact désactivé dans Dolibarr
            existant.save(update_fields=["parti_le"])
        _noter_repris("contact", ident, existant)

    # Contrats
    def contrats(self):
        for contrat in self.source.lister("contrats"):
            ident = contrat.get("id")
            if _entier(contrat.get("statut"), 1) == 0:
                self.rapport.noter("contrats", ident, "brouillon, ignoré")
                continue
            client = self._client_de(contrat.get("socid"))
            if client is None:
                self.rapport.noter("contrats", ident, "aucun client repris pour ce contrat, ignoré")
                continue
            v, services = valeurs_contrat(contrat, self.type_contrat)
            if v["debut"] is None:
                self.rapport.noter("contrats", ident, "aucune date de début, ignoré", "erreurs")
                continue
            lignes = lignes_contrat(contrat, self.mois_produits)
            self._une("contrats", ident, self._contrat, ident, client, v, services, lignes,
                      dates_anterieures(contrat))

    def _contrat(self, ident, client, v, services, lignes=None, anciennes=(None, None)):
        pk = _repris("contrat", ident)
        contrat = Contrat.objects.filter(pk=pk, client=client).first() if pk else None
        if contrat is None:
            contrat = Contrat(client=client, **v)
            contrat.full_clean()
            contrat.save()
            self.rapport.compter("contrats", "crees", ident, f"{contrat.intitule} ({client.code_client})")
        else:
            v.pop("type")
            # Dates écrites par une reprise d'avant la 2.4.1 (début et fin de la période en cours des
            # lignes) : remplacées par les bonnes, sauf si elles ont été retouchées dans le PSA depuis.
            if (contrat.debut, contrat.fin) == anciennes and anciennes != (v["debut"], v["fin"]):
                contrat.debut, contrat.fin = v["debut"], v["fin"]
                contrat.full_clean()
                contrat.save()
            if _affecter(contrat, v, self.maj):
                contrat.full_clean()
                contrat.save()
                self.rapport.compter("contrats", "completes", ident, f"{contrat.intitule} ({client.code_client})")
            else:
                self.rapport.compter("contrats", "inchanges", ident, f"{contrat.intitule} ({client.code_client})")
        deja = {normaliser(s.libelle) for s in contrat.services_couverts.all()}
        for libelle, quantite, notes in services:
            if normaliser(libelle) not in deja:
                ServiceCouvert.objects.create(contrat=contrat, libelle=libelle, quantite=quantite, notes=notes)
                deja.add(normaliser(libelle))
        if lignes:
            self._lignes(ident, contrat, *lignes)
        _noter_repris("contrat", ident, contrat)

    def _article_de(self, ligne):
        pk = _repris("produit", ligne["produit"]) if ligne["produit"] else None
        article = Article.objects.filter(pk=pk).first() if pk else None
        if article is None and ligne["reference"]:
            article = Article.objects.filter(reference=ligne["reference"]).first()
        return article

    def _lignes(self, ident, contrat, lignes, valeurs):
        """Lignes du contrat Dolibarr → lignes des conditions du contrat, reliées aux articles du catalogue.

        Les conditions créées ici ne facturent pas (« facturer les échéances » décoché) : tant que
        Dolibarr facture, le PSA ne doit pas préparer les mêmes échéances. On les active contrat par
        contrat au moment de quitter Dolibarr."""
        from facturation.contrats import ouvrir_conditions
        from facturation.models import ConditionsContrat, LigneContrat
        if not ConditionsContrat.objects.filter(contrat=contrat).exists():
            conditions = ouvrir_conditions(contrat)
            conditions.facturer = False
            for champ, valeur in valeurs.items():
                setattr(conditions, champ, valeur)
            conditions.save()
        conditions = contrat.conditions
        for ligne in lignes:
            article = self._article_de(ligne)
            cle = f"{ident}:{ligne['id']}" if ligne["id"] else ""
            pk = _repris("ligne_contrat", cle) if cle else None
            existante = conditions.lignes.filter(pk=pk).first() if pk else None
            if existante is None and not cle:
                # Sans identifiant de ligne, on reconnaît la ligne à son article ou à son libellé.
                existante = (conditions.lignes.filter(article=article).first() if article
                             else conditions.lignes.filter(libelle=ligne["libelle"]).first())
            valeurs = {k: ligne[k] for k in ("libelle", "quantite", "prix_mensuel", "remise", "fin", "ordre")}
            if article is None and ligne["reference"]:
                self.rapport.noter("contrats", ident, f"article « {ligne['reference']} » absent du catalogue : "
                                   f"ligne « {ligne['libelle']} » reprise sans article")
            if existante is None:
                existante = LigneContrat(conditions=conditions, article=article,
                                         unite=article.get_unite_display()[:30] if article else "", **valeurs)
                existante.full_clean()
                existante.save()
            else:
                modifie = _affecter(existante, valeurs, self.maj)
                if article is not None and existante.article_id is None:
                    existante.article = article
                    modifie = True
                if modifie:
                    existante.full_clean()
                    existante.save()
            if cle:
                _noter_repris("ligne_contrat", cle, existante)

    # Parc
    def parc(self, lignes):
        for numero, v in lignes:
            tiers = v.pop("tiers", "")
            client = self._client_de(tiers) or self.codes.get(normaliser(tiers)) or Client.objects.filter(
                reference_externe__iexact=tiers).first()
            if client is None:
                self.rapport.noter("parc", f"ligne {numero}", f"tiers « {tiers} » inconnu, ignoré")
                continue
            if not (v.get("nom") or v.get("numero_serie")):
                self.rapport.noter("parc", f"ligne {numero}", "ni nom ni numéro de série, ignoré")
                continue
            self._une("parc", f"ligne {numero}", self._appareil, numero, client, v)

    def _appareil(self, numero, client, v):
        type_ = TYPES_APPAREIL.get(normaliser(v.pop("type", "")), Appareil.Type.AUTRE)
        v = {k: _coupe(Appareil, k, val) for k, val in v.items()}
        appareil = None
        if v.get("numero_serie"):
            appareil = Appareil.objects.filter(client=client, numero_serie=v["numero_serie"]).first()
        elif v.get("nom"):
            appareil = Appareil.objects.filter(client=client, numero_serie="", nom=v["nom"]).first()
        if appareil is None:
            appareil = Appareil.objects.create(client=client, type=type_, saisi_a_la_main=True, **v)
            self.rapport.compter("parc", "crees", f"ligne {numero}", f"{appareil} ({client.code_client})")
        elif _affecter(appareil, v, self.maj):
            appareil.save()
            self.rapport.compter("parc", "completes", f"ligne {numero}", f"{appareil} ({client.code_client})")
        else:
            self.rapport.compter("parc", "inchanges", f"ligne {numero}", f"{appareil} ({client.code_client})")
