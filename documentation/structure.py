"""Modifier un plan (documentation d'un client ou modèle) : ajouter, renommer, déplacer, supprimer.

Les sections restent des lignes à plat (partie, chapitre, titre, ordre) ; Plan les regroupe en arbre,
applique un geste, puis réécrit l'ordre. Une partie ou un chapitre se désigne par une de ses sections :
l'adresse reste juste si quelqu'un d'autre a modifié le plan entre-temps.

Les titres sont les lignes « ## » du texte d'une section (de sa trame dans un modèle).
"""
import re

from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _, gettext_lazy

from . import plan as trames
from .modeles_depart import BLOCS
from .models import Documentation, ModeleDocumentation, Section, SectionModele

LONGUEURS = {"partie": 60, "chapitre": 120, "section": 120, "titre": 120}


class ErreurPlan(Exception):
    """Geste impossible ; le message est destiné à l'écran."""


# --- Titres « ## » dans un texte ------------------------------------------------------------------

def decouper(md):
    """[(titre ou None, texte)] : le texte avant le premier « ## », puis un bloc par titre."""
    blocs, code = [[None, []]], False
    for ligne in (md or "").replace("\r", "").split("\n"):
        if ligne.startswith("```"):
            code = not code
        m = None if code else re.match(r"^##\s+(.*?)\s*$", ligne)
        if m:
            blocs.append([m.group(1), []])
        else:
            blocs[-1][1].append(ligne)
    return [[t, "\n".join(c).strip("\n")] for t, c in blocs]


def recoller(blocs):
    return "\n\n".join(x for t, c in blocs for x in ([f"## {t}"] if t is not None else []) + ([c] if c else []))


def titres(md):
    return [t for t, _texte in decouper(md)[1:]]


# --- Arbre ----------------------------------------------------------------------------------------

class Chapitre:
    niveau = "chapitre"

    def __init__(self, nom, sections=()):
        self.nom, self.sections = nom, list(sections)

    @property
    def id(self):
        return self.sections[0].pk

    @property
    def directe(self):
        """La section sans titre, dont le texte est rangé directement sous le chapitre."""
        return next((s for s in self.sections if not s.titre), None)

    @property
    def titrees(self):
        return [s for s in self.sections if s.titre]

    @property
    def rempli(self):
        return any(s.contenu.strip() for s in self.sections)


class Partie:
    niveau = "partie"

    def __init__(self, nom, chapitres=()):
        self.nom, self.chapitres = nom, list(chapitres)

    @property
    def id(self):
        return self.chapitres[0].id

    @property
    def rempli(self):
        return any(c.rempli for c in self.chapitres)


class Plan:
    """Le plan d'un propriétaire qui a des `sections` (LigneDePlan). Sans `corbeille`, c'est un modèle.
    Les documents de projet s'en servent aussi (documents_projet/plan.py)."""
    blocs_types = BLOCS
    partie_neuve = gettext_lazy("Nouvelle partie")

    def __init__(self, proprietaire):
        self.proprietaire = proprietaire
        self.est_modele = not hasattr(proprietaire, "corbeille")
        self.Section, self.lien = proprietaire.sections.model, proprietaire.sections.field.name
        self.parties, self.retirees, self.neuves = [], [], []
        for s in proprietaire.sections.all():
            if not self.parties or self.parties[-1].nom != s.partie:
                self.parties.append(Partie(s.partie))
            chapitres = self.parties[-1].chapitres
            if not chapitres or chapitres[-1].nom != s.chapitre:
                chapitres.append(Chapitre(s.chapitre))
            chapitres[-1].sections.append(s)

    # Recherche
    def lieu(self, pk):
        for p in self.parties:
            for c in p.chapitres:
                for s in c.sections:
                    if s.pk == pk:
                        return p, c, s
        raise ErreurPlan(_("Cet élément n'est plus dans le plan. La page a été remise à jour."))

    def sections(self):
        return [s for p in self.parties for c in p.chapitres for s in c.sections]

    def cle(self, souhait):
        """Une clé libre. Les clés maison commencent par « x- » : jamais prises pour celles d'un modèle."""
        prises = {s.cle for s in self.sections()} | {s.cle for s in self.retirees}
        base, n, cle = souhait[:34], 2, souhait[:34]
        while cle in prises:
            cle, n = f"{base}-{n}", n + 1
        return cle

    def neuve(self, titre="", cle=None, aide="", trame=""):
        champs = {"cle": self.cle(cle or "x-" + (slugify(titre) or "texte")), "titre": titre, "aide": aide}
        champs |= {self.lien: self.proprietaire, "contenu" if self.est_modele else "trame": trame}
        s = self.Section(**champs)
        self.neuves.append(s)
        return s

    def oter(self, section):
        """Marque la section à effacer (une section neuve n'est simplement pas créée)."""
        if section in self.neuves:
            self.neuves.remove(section)
        else:
            self.retirees.append(section)

    # Écriture
    def enregistrer(self, utilisateur=None):
        ordre, changees, precedente = 0, [], None
        for p in self.parties:
            if not p.chapitres:
                continue
            p.nom = _distinct(p.nom, precedente, LONGUEURS["partie"])
            precedente, chapitre = p.nom, None
            for c in p.chapitres:
                c.nom = _distinct(c.nom, chapitre, LONGUEURS["chapitre"])
                chapitre = c.nom
                if not c.sections:  # la dernière section est partie : le chapitre reste, vide
                    c.sections.append(self.neuve(cle="x-" + (slugify(c.nom) or "chapitre")))
                self._ranger(c)
                for s in c.sections:
                    avant = (s.partie, s.chapitre, s.ordre)
                    s.partie, s.chapitre, s.ordre = p.nom, c.nom, ordre
                    if s.pk and avant != (p.nom, c.nom, ordre):
                        changees.append(s)
                    ordre += 10
        if not self.est_modele:
            Supprimee = self.proprietaire.corbeille.model
            Supprimee.objects.bulk_create([
                Supprimee(**{self.lien: self.proprietaire}, supprimee_par=utilisateur,
                          **{c: getattr(s, c) for c in ("cle", "partie", "chapitre", "titre", "ordre",
                                                        "aide", "contenu", "trame")})
                for s in self.retirees if s.contenu.strip()])
        self.Section.objects.filter(pk__in=[s.pk for s in self.retirees]).delete()
        self.Section.objects.bulk_update(changees, ["partie", "chapitre", "ordre"])
        self.Section.objects.bulk_create(self.neuves)
        self.proprietaire.save(update_fields=["modifie_le"])

    def _ranger(self, chapitre):
        """Au plus un texte directement sous le chapitre, en premier, et seulement s'il est utile."""
        for d in [s for s in chapitre.sections if not s.titre and not s.contenu.strip()]:
            if len(chapitre.sections) > 1:  # chapitre sans texte propre : ses sections le remplacent
                chapitre.sections.remove(d)
                self.oter(d)
        chapitre.sections.sort(key=lambda s: bool(s.titre))
        for s in [s for s in chapitre.sections if not s.titre][1:]:
            s.titre = _nom_libre(chapitre.nom, [x.titre for x in chapitre.sections])
            if s.pk:
                s.save(update_fields=["titre"])

    # Gestes
    def ajouter(self, niveau, pk=None):
        if niveau == "partie":
            s = self.neuve(cle="x-chapitre")
            self.parties.append(Partie(str(self.partie_neuve), [Chapitre(_("Nouveau chapitre"), [s])]))
            return s, "partie"
        p, c, s = self.lieu(pk)
        if niveau == "chapitre":
            n = self.neuve(cle="x-chapitre")
            p.chapitres.append(Chapitre(_nom_libre(_("Nouveau chapitre"), [x.nom for x in p.chapitres]), [n]))
            return n, "chapitre"
        if niveau == "section":
            n = self.neuve(_nom_libre(_("Nouvelle section"), [x.titre for x in c.sections]))
            c.sections.append(n)
            return n, "section"
        if niveau == "titre":
            blocs = decouper(s.contenu)
            blocs.append([_nom_libre(_("Nouveau titre"), [t for t, _x in blocs if t]), "[[" + _("à rédiger") + "]]"])
            self._texte(s, blocs)
            return s, "titre"
        raise ErreurPlan(_("Geste inconnu."))

    def renommer(self, niveau, pk, nom, rang=None, ancien=None):
        nom = re.sub(r"\s+", " ", nom).strip()[:LONGUEURS.get(niveau, 120)]
        if not nom:
            raise ErreurPlan(_("Le nom ne peut pas être vide."))
        p, c, s = self.lieu(pk)
        if niveau == "partie":
            p.nom = nom
        elif niveau == "chapitre":
            c.nom = nom
        elif niveau == "section":
            s.titre = nom
            s.save(update_fields=["titre"])
        elif niveau == "titre":
            blocs = decouper(s.contenu)
            blocs[self._rang(blocs, rang, ancien)][0] = nom
            self._texte(s, blocs)

    def supprimer(self, niveau, pk, rang=None, ancien=None, utilisateur=None):
        p, c, s = self.lieu(pk)
        if niveau == "partie":
            retirees = [x for y in p.chapitres for x in y.sections]
            self.parties.remove(p)
        elif niveau == "chapitre":
            retirees = c.sections
            p.chapitres.remove(c)
        elif niveau == "section":
            retirees = [s]
            c.sections.remove(s)
        else:
            blocs = decouper(s.contenu)
            titre, texte = blocs.pop(self._rang(blocs, rang, ancien))
            self._texte(s, blocs)
            if texte.strip() not in ("", "[[" + _("à rédiger") + "]]") and not self.est_modele:
                self.proprietaire.corbeille.create(
                    cle="x-titre", partie=p.nom, chapitre=c.nom, titre=titre[:120],
                    ordre=s.ordre + 1, contenu=texte, supprimee_par=utilisateur)
            return
        for x in retirees:
            self.oter(x)

    def deplacer(self, niveau, pk, sens, rang=None, ancien=None):
        """Un cran vers le haut (-1) ou le bas (1) ; au bord, l'élément passe dans le voisin."""
        p, c, s = self.lieu(pk)
        if niveau == "titre":
            blocs = decouper(s.contenu)
            i = self._rang(blocs, rang, ancien)
            if 1 <= i + sens < len(blocs):
                blocs[i], blocs[i + sens] = blocs[i + sens], blocs[i]
                self._texte(s, blocs)
            return
        if niveau == "partie":
            _echanger(self.parties, p, sens)
        elif niveau == "chapitre":
            if not _echanger(p.chapitres, c, sens):
                voisine = _voisin(self.parties, p, sens)
                if voisine:
                    p.chapitres.remove(c)
                    voisine.chapitres.insert(len(voisine.chapitres) if sens < 0 else 0, c)
        elif not _echanger(c.sections, s, sens, lambda x: x.titre):
            voisin = _voisin([x for y in self.parties for x in y.chapitres], c, sens)
            if voisin:
                c.sections.remove(s)
                voisin.sections.insert(len(voisin.sections) if sens < 0 else 0, s)

    def poser_avant(self, niveau, pk, cible):
        """Glisser-déposer : place l'élément juste avant un autre du même niveau."""
        p, c, s = self.lieu(pk)
        p2, c2, s2 = self.lieu(cible)
        element, source, but, cible = {
            "partie": (p, self.parties, self.parties, p2),
            "chapitre": (c, p.chapitres, p2.chapitres, c2),
            "section": (s, c.sections, c2.sections, s2)}[niveau]
        if element is cible:
            return
        source.remove(element)
        but.insert(but.index(cible), element)

    def ajouter_bloc(self, code, nom, pk_partie=None):
        """Un chapitre prêt à l'emploi, après le dernier du même genre, sinon à la fin de la partie choisie."""
        if code not in self.blocs_types:
            raise ErreurPlan(_("Chapitre type inconnu."))
        _libelle, chapitre, sections = self.blocs_types[code]
        nom = re.sub(r"\s+", " ", nom).strip()[:80] or _("à nommer")
        n = 2 if code == "site" else 1
        cles = {s.cle for s in self.sections()}
        while any(c.startswith(f"{code}{n}-") for c in cles):
            n += 1
        neuf = Chapitre((_(chapitre) % {"nom": nom})[:120], [
            self.neuve(_(titre), cle=f"{code}{n}-{cle}", aide=_(aide), trame=trames.trame(cle))
            for cle, titre, aide in sections])
        motif = re.compile(rf"^{code}\d+-" + (r"|^(reseau|serveurs|imprimantes)$" if code == "site" else ""))
        for p in reversed(self.parties):
            for c in reversed(p.chapitres):
                if any(motif.match(s.cle) for s in c.sections):
                    p.chapitres.insert(p.chapitres.index(c) + 1, neuf)
                    return neuf.sections[0]
        if pk_partie:
            partie = self.lieu(pk_partie)[0]
        elif self.parties:
            partie = self.parties[-1]
        else:
            partie = Partie(str(self.partie_neuve))
            self.parties.append(partie)
        partie.chapitres.append(neuf)
        return neuf.sections[0]

    def inserer(self, source, contenu=""):
        """Ajoute une section venue d'un modèle ou de la corbeille, dans son chapitre s'il existe encore."""
        n = self.neuve(source.titre, cle=source.cle, aide=source.aide, trame=source.trame)
        if contenu:
            n.contenu = contenu
        partie = next((p for p in self.parties if p.nom == source.partie), None)
        if partie is None:
            partie = Partie(source.partie)
            self.parties.append(partie)
        chapitre = next((c for c in partie.chapitres if c.nom == source.chapitre), None)
        if chapitre is None:
            chapitre = Chapitre(source.chapitre)
            suivants = [c for c in partie.chapitres if c.sections[0].ordre >= source.ordre]
            partie.chapitres.insert(partie.chapitres.index(suivants[0]) if suivants else len(partie.chapitres), chapitre)
        # À sa place d'origine : le plan est renuméroté après chaque suppression.
        rang = next((i for i, s in enumerate(chapitre.sections) if s.ordre >= source.ordre), len(chapitre.sections))
        n.ordre = source.ordre
        chapitre.sections.insert(rang, n)
        return n

    # Titres
    def _rang(self, blocs, rang, ancien):
        """Position du titre, vérifiée : le texte a pu changer depuis l'affichage."""
        if rang and 1 <= rang < len(blocs) and (ancien is None or blocs[rang][0] == ancien):
            return rang
        raise ErreurPlan(_("Ce titre a changé entre-temps. La page a été remise à jour."))

    def _texte(self, section, blocs):
        section.contenu = recoller(blocs)
        section.save(update_fields=["contenu"] + ([] if self.est_modele else ["modifie_le"]))


def _voisin(liste, element, sens):
    i = liste.index(element) + sens
    return liste[i] if 0 <= i < len(liste) else None


def _echanger(liste, element, sens, garde=lambda x: True):
    voisin = _voisin(liste, element, sens)
    if voisin is None or not garde(voisin):
        return False
    i, j = liste.index(element), liste.index(voisin)
    liste[i], liste[j] = liste[j], liste[i]
    return True


def _nom_libre(nom, pris):
    n, propose = 2, nom
    while propose in pris:
        propose, n = f"{nom} {n}", n + 1
    return propose


def _distinct(nom, precedent, longueur):
    """Deux voisins de même nom n'en feraient plus qu'un : le second reçoit un numéro."""
    if nom != precedent:
        return nom
    m = re.fullmatch(r"(.*) \((\d+)\)", nom)
    base, n = (m.group(1), int(m.group(2)) + 1) if m else (nom, 2)
    return f"{base[:longueur - 6]} ({n})"


# --- Documentation et modèles ---------------------------------------------------------------------

def manquantes(doc):
    """Les sections du modèle suivi qui ne sont pas dans la documentation du client."""
    if not doc.modele:
        return []
    presentes = {s.cle for s in doc.sections.all()}
    return [s for s in doc.modele.sections.all() if s.cle not in presentes]


@transaction.atomic
def completer(doc, ids):
    """Ajoute les sections choisies du modèle ; ne touche à rien d'autre."""
    plan, choisies = Plan(doc), [s for s in manquantes(doc) if s.pk in ids]
    for s in choisies:
        plan.inserer(s)
    plan.enregistrer()
    return len(choisies)


@transaction.atomic
def changer_modele(doc, modele):
    """Repart du plan d'un autre modèle sans perdre de texte : une section rédigée rejoint celle qui
    porte la même clé, sinon elle garde ses titres à la fin du plan. Les sections vides sont remplacées."""
    actuelles = {s.cle: s for s in doc.sections.all()}
    neuves, gardees, ordre = [], [], 0
    for m in modele.sections.all():
        s, ordre = actuelles.pop(m.cle, None), m.ordre
        if s is None:
            neuves.append(Section.depuis(m, doc))
            continue
        for champ in ("partie", "chapitre", "titre", "ordre", "aide"):
            setattr(s, champ, getattr(m, champ))
        s.trame = m.contenu
        gardees.append(s)
    for s in actuelles.values():
        if s.contenu.strip():
            ordre += 10
            s.ordre = ordre
            gardees.append(s)
        else:
            s.delete()
    Section.objects.bulk_update(gardees, ["partie", "chapitre", "titre", "ordre", "aide", "trame"])
    Section.objects.bulk_create(neuves)
    doc.modele = modele
    doc.save()
    Plan(Documentation.objects.get(pk=doc.pk)).enregistrer()


@transaction.atomic
def nouveau_modele(nom, source=None):
    """Un modèle vide, ou copié d'un modèle ou d'un client : plan, aides et trames, jamais les textes."""
    modele = ModeleDocumentation.objects.create(nom=nom, modifie_le=timezone.now())
    if source is not None:
        if isinstance(source, ModeleDocumentation):
            modele.pour_qui, modele.description = source.pour_qui, source.description
            modele.save()
        SectionModele.objects.bulk_create([
            SectionModele(modele=modele, contenu=s.trame, **{c: getattr(s, c) for c in (
                "cle", "partie", "chapitre", "titre", "ordre", "aide")}) for s in source.sections.all()])
    return modele
