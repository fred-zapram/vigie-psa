"""Les quatre vues du pipeline : Colonnes, Tableau, Prévision et Priorités.

Toutes partent des mêmes affaires et des mêmes filtres (recherche, commercial) : passer d'une vue à
l'autre ne change que la façon de regarder. Les pistes à traiter sont montrées à côté des affaires,
sans jamais entrer dans les montants.
"""
import calendar
from datetime import date
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _, ngettext

from .models import Etape, Opportunite, Piste, Proposition

# Au-delà, une affaire qui n'a pas changé d'étape est signalée.
JOURS_SANS_AVANCER = 30
MOIS_PREVISION = 4
TRIS = ("", "valeur", "cloture", "relance", "age")
ICONES = {"colonnes": "pipeline", "tableau": "tableau", "prevision": "prevision", "priorites": "alerte"}


def mois_suivant(jour):
    return date(jour.year + jour.month // 12, jour.month % 12 + 1, 1)


def date_dans_le_mois(mois, ancienne=None):
    """« 2027-02 » et l'ancienne date → même jour en février (au plus le dernier du mois).
    Sans ancienne date : le dernier jour du mois. Vide → None. ValueError si illisible."""
    if not mois:
        return None
    premier = date.fromisoformat(f"{mois}-01")
    dernier = calendar.monthrange(premier.year, premier.month)[1]
    jour = premier.replace(day=min(ancienne.day, dernier) if ancienne else dernier)
    # Le mois en cours : jamais une date déjà passée.
    aujourdhui = timezone.localdate()
    if (jour.year, jour.month) == (aujourdhui.year, aujourdhui.month):
        jour = max(jour, aujourdhui)
    return jour


def somme(affaires, attribut="valeur"):
    return sum((getattr(o, attribut) for o in affaires), Decimal(0))


class Pipeline:
    def __init__(self, utilisateur, q="", commercial="", tri=""):
        self.aujourdhui = timezone.localdate()
        self.q, self.tri = q, tri
        self.commercial = commercial if commercial in ("moi", "aucun") or commercial.isdecimal() else ""
        affaires = (Opportunite.objects.select_related("client", "etape", "responsable")
                    .prefetch_related("activites", "propositions__lignes")
                    .filter(Q(etape__nature=Etape.Nature.EN_COURS)
                            | Q(close_le__gte=self.aujourdhui.replace(day=1))))
        pistes = (Piste.objects.select_related("client", "responsable").prefetch_related("activites")
                  .exclude(statut=Piste.Statut.ECARTEE).filter(opportunites__isnull=True)
                  .order_by("-score", "-cree_le"))
        if q:
            affaires = affaires.filter(Q(intitule__icontains=q) | Q(client__nom__icontains=q)
                                       | Q(client__code_client__icontains=q))
            pistes = pistes.filter(Q(nom__icontains=q) | Q(societe__icontains=q) | Q(client__nom__icontains=q)
                                   | Q(contact_nom__icontains=q))
        if self.commercial:
            choix = {"moi": Q(responsable=utilisateur), "aucun": Q(responsable__isnull=True)}.get(
                self.commercial) or Q(responsable_id=int(self.commercial))
            affaires, pistes = affaires.filter(choix), pistes.filter(choix)
        self.affaires = [self._preparer(o) for o in affaires]
        self.ouvertes = [o for o in self.affaires if not o.etape.est_close]
        self.pistes = list(pistes)
        for p in self.pistes:
            p.prochaine = next((a for a in p.activites.all() if not a.fait), None)

    def _preparer(self, o):
        """Ce que toutes les vues montrent d'une affaire, dont ses points d'attention."""
        o.prochaine = next((a for a in o.activites.all() if not a.fait), None)
        o.ref = o.proposition_de_reference
        o.jours_etape = max((self.aujourdhui - o.etape_depuis).days, 0)
        o.alertes = []  # (code, ton, libellé), la plus pressante d'abord
        if o.etape.est_close:
            return o
        if o.prochaine and o.prochaine.en_retard:
            o.alertes.append(("relance", "alerte", _("Relance en retard")))
        if o.cloture_prevue and o.cloture_prevue < self.aujourdhui:
            o.alertes.append(("cloture", "alerte", _("Clôture dépassée")))
        if (o.ref and o.ref.statut == Proposition.Statut.ENVOYEE and o.ref.validite
                and o.ref.validite < self.aujourdhui):
            o.alertes.append(("devis", "alerte", _("Devis expiré")))
        if not o.prochaine:
            o.alertes.append(("endormie", "attention", _("Aucune relance prévue")))
        if o.jours_etape > JOURS_SANS_AVANCER:
            o.alertes.append(("bloquee", "attention", ngettext(
                "%(n)s jour sans avancer", "%(n)s jours sans avancer", o.jours_etape) % {"n": o.jours_etape}))
        return o

    def resume(self):
        return {
            "nombre": len(self.ouvertes),
            "total": somme(self.ouvertes),
            "pondere": somme(self.ouvertes, "valeur_ponderee"),
            "gagne": somme(o for o in self.affaires if o.etape.nature == Etape.Nature.GAGNEE),
            "a_traiter": sum(1 for o in self.ouvertes if o.alertes),
            "pistes": self.pistes,
        }

    # --- Les vues ---------------------------------------------------------------

    def colonnes(self):
        """Où en est chaque affaire : une colonne par étape."""
        colonnes = []
        for e in Etape.objects.all():
            lot = [o for o in self.affaires if o.etape_id == e.pk]
            colonnes.append({"etape": e, "affaires": lot, "valeur": somme(lot)})
        return {"colonnes": colonnes,
                "etapes_ouvertes": [c for c in colonnes if not c["etape"].est_close],
                "etapes_closes": [c for c in colonnes if c["etape"].est_close]}

    def tableau(self):
        """Tout sur une ligne, groupé par étape, modifiable sur place."""
        loin = date.max
        cles = {
            "valeur": lambda o: -o.valeur,
            "cloture": lambda o: o.cloture_prevue or loin,
            "relance": lambda o: o.prochaine.echeance if o.prochaine else date.min,
            "age": lambda o: -o.jours_etape,
        }
        groupes = []
        for e in Etape.objects.filter(nature=Etape.Nature.EN_COURS):
            lot = [o for o in self.ouvertes if o.etape_id == e.pk]
            if self.tri:
                lot.sort(key=cles[self.tri])
            groupes.append({"etape": e, "affaires": lot, "valeur": somme(lot)})
        return {"groupes": groupes, "etapes": list(Etape.objects.all())}

    def prevision(self):
        """Quand l'argent rentre : une colonne par mois de clôture prévue."""
        debut = self.aujourdhui.replace(day=1)
        mois = [debut]
        while len(mois) < MOIS_PREVISION:
            mois.append(mois_suivant(mois[-1]))
        fin = mois_suivant(mois[-1])
        retard = [o for o in self.ouvertes if o.cloture_prevue and o.cloture_prevue < self.aujourdhui]
        a_venir = [o for o in self.ouvertes if o.cloture_prevue and o.cloture_prevue >= self.aujourdhui]
        colonnes = []
        if retard:
            colonnes.append({"nom": _("Date dépassée"), "affaires": retard, "genre": "retard"})
        for m in mois:
            colonnes.append({"mois": m, "cle": m.strftime("%Y-%m"), "genre": "mois",
                             "affaires": [o for o in a_venir if o.cloture_prevue.replace(day=1) == m]})
        plus_tard = [o for o in a_venir if o.cloture_prevue >= fin]
        if plus_tard:
            colonnes.append({"nom": _("Plus tard"), "affaires": plus_tard, "genre": "tard"})
        colonnes.append({"nom": _("Sans date"), "cle": "", "genre": "sans",
                         "affaires": [o for o in self.ouvertes if not o.cloture_prevue]})
        for c in colonnes:
            c["affaires"].sort(key=lambda o: (o.cloture_prevue or date.max, -o.valeur))
            c["valeur"], c["pondere"] = somme(c["affaires"]), somme(c["affaires"], "valeur_ponderee")
        pic = max((c["valeur"] for c in colonnes), default=0) or 1
        for c in colonnes:
            c["largeur"], c["largeur_ponderee"] = int(c["valeur"] / pic * 100), int(c["pondere"] / pic * 100)
        return {"colonnes": colonnes}

    def priorites(self):
        """Quoi faire maintenant : chaque affaire une seule fois, sous son point le plus pressant."""
        titres = [
            ("relance", _("Relances en retard"), _("Une promesse de rappel n'a pas été tenue.")),
            ("cloture", _("Dates de clôture dépassées"), _("À signer, à repousser ou à classer perdues.")),
            ("devis", _("Devis expirés"), _("Le client n'a pas répondu avant la fin de validité.")),
            ("endormie", _("Aucune relance prévue"), _("Personne n'a prévu de rappeler ce client.")),
            ("bloquee", _("Affaires qui n'avancent plus"),
             _("Plus de %(n)s jours à la même étape.") % {"n": JOURS_SANS_AVANCER}),
        ]
        groupes = []
        for code, titre, aide in titres:
            lot = [o for o in self.ouvertes if o.alertes and o.alertes[0][0] == code]
            if lot:
                lot.sort(key=lambda o: -o.valeur_ponderee)
                groupes.append({"code": code, "titre": titre, "aide": aide, "affaires": lot, "valeur": somme(lot)})
        return {"groupes": groupes, "en_jeu": somme(o for o in self.ouvertes if o.alertes)}
