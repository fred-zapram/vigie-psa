"""Planning des projets et des ressources : qui fait quoi, quel jour.

Une frise de jours (1, 2 ou 4 semaines) avec, en haut, les projets ouverts sur leur durée prévue
et, en bas, une ligne par membre de l'équipe avec ses tâches planifiées et sa charge du jour
(estimations réparties sur les jours ouvrés de la tâche).
"""
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Q

from .models import Projet, Tache

OUVERTS = [Projet.Statut.A_DEMARRER, Projet.Statut.EN_COURS, Projet.Statut.EN_PAUSE]
DUREES = (7, 14, 28)


@dataclass
class Barre:
    objet: object
    debut: date
    fin: date
    col: int = 1
    span: int = 1
    voie: int = 1
    coupe_avant: bool = False
    coupe_apres: bool = False


@dataclass
class Ligne:
    titre: str
    personne: object = None
    barres: list = field(default_factory=list)
    voies: int = 1
    charge: list = field(default_factory=list)  # [(minutes, ton)] par jour


def fenetre(du, duree):
    """Lundi de la semaine de « du », et la liste des jours affichés."""
    depart = du - timedelta(days=du.weekday())
    return depart, [depart + timedelta(days=i) for i in range(duree)]


def _placer(barres, jours):
    """Colonnes de chaque barre dans la frise et voies sans chevauchement (glouton)."""
    premier, dernier = jours[0], jours[-1]
    fins_des_voies = []
    for b in sorted(barres, key=lambda b: (b.debut, b.fin)):
        a, z = max(b.debut, premier), min(b.fin, dernier)
        b.col = (a - premier).days + 1
        b.span = (z - a).days + 1
        b.coupe_avant, b.coupe_apres = b.debut < premier, b.fin > dernier
        for i, fin in enumerate(fins_des_voies):
            if fin < a:
                fins_des_voies[i] = z
                b.voie = i + 1
                break
        else:
            fins_des_voies.append(z)
            b.voie = len(fins_des_voies)
    return max(1, len(fins_des_voies))


def _charge(taches, jours):
    """Minutes prévues par jour : estimation répartie sur les jours ouvrés couverts par la tâche."""
    capacite = settings.PROJETS_HEURES_JOUR * 60
    minutes = {j: 0 for j in jours}
    for t in taches:
        if not t.estimation_min or t.statut in (Tache.Statut.FAITE, Tache.Statut.ANNULEE):
            continue
        couverts = [t.jour_debut + timedelta(days=i) for i in range((t.jour_fin - t.jour_debut).days + 1)]
        ouvres = [j for j in couverts if j.weekday() < 5] or couverts
        part = t.estimation_min / len(ouvres)
        for j in ouvres:
            if j in minutes:
                minutes[j] += part
    resultat = []
    for j in jours:
        m = round(minutes[j])
        ton = "" if not m else ("alerte" if m > capacite else "attention" if m >= capacite * 0.85 else "ok")
        resultat.append((m, ton))
    return resultat


def planning(du, duree, personnes, seulement=None):
    """Projets et lignes de ressources de la fenêtre. ``personnes`` : l'équipe affichée."""
    depart, jours = fenetre(du, duree)
    fin = jours[-1]
    projets = list(
        Projet.objects.filter(statut__in=OUVERTS, date_debut__isnull=False, date_debut__lte=fin)
        .filter(Q(date_fin_prevue__gte=depart) | Q(date_fin_prevue__isnull=True, date_debut__gte=depart))
        .select_related("client", "responsable").prefetch_related("membres", "taches__assigne")
        .order_by("date_debut", "numero"))
    if seulement:
        projets = [p for p in projets if seulement in [u.pk for u in p.equipe()]]
    barres_projets = [Barre(p, p.date_debut, max(p.date_fin_prevue or p.date_debut, p.date_debut)) for p in projets]
    # Une ligne par projet : la frise reste lisible même quand les projets se chevauchent.
    lignes_projets = []
    for b in barres_projets:
        ligne = Ligne(titre=b.objet.nom, barres=[b])
        _placer(ligne.barres, jours)
        lignes_projets.append(ligne)

    taches = list(
        Tache.objects.exclude(statut=Tache.Statut.ANNULEE).exclude(projet__statut=Projet.Statut.ANNULE)
        .filter(Q(debut__isnull=False) | Q(echeance__isnull=False))
        .filter(Q(debut__lte=fin) | Q(debut__isnull=True, echeance__lte=fin))
        .filter(Q(echeance__gte=depart) | Q(echeance__isnull=True, debut__gte=depart))
        .select_related("projet__client", "assigne").order_by("debut", "echeance"))
    par_personne = {}
    for t in taches:
        par_personne.setdefault(t.assigne_id, []).append(t)
    lignes = []
    for u in personnes:
        if seulement and u.pk != seulement:
            continue
        siennes = par_personne.get(u.pk, [])
        ligne = Ligne(titre=u.get_full_name() or u.username, personne=u,
                      barres=[Barre(t, t.jour_debut, t.jour_fin) for t in siennes])
        ligne.voies = _placer(ligne.barres, jours)
        ligne.charge = _charge(siennes, jours)
        lignes.append(ligne)
    sans = par_personne.get(None, [])
    if sans and not seulement:
        ligne = Ligne(titre="", barres=[Barre(t, t.jour_debut, t.jour_fin) for t in sans])
        ligne.voies = _placer(ligne.barres, jours)
        lignes.append(ligne)
    sans_dates = Projet.objects.filter(statut__in=OUVERTS, date_debut__isnull=True).count()
    return {"jours": jours, "debut": depart, "fin": fin, "projets": lignes_projets, "ressources": lignes,
            "sans_dates": sans_dates, "nb_taches": len(taches)}
