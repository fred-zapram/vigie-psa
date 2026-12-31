"""Plan d'un document de projet : chapitre › section › titre, et chapitres prêts à l'emploi."""
from django.utils.translation import gettext as _

from documentation.structure import Chapitre, ErreurPlan, Partie, Plan

from .modeles_depart import CHAPITRES


class PlanDocument(Plan):
    blocs_types = CHAPITRES
    partie_neuve = ""  # un seul niveau de moins : la partie existe, sans nom et jamais affichée

    def ajouter(self, niveau, pk=None):
        section, niveau = super().ajouter(niveau, pk)
        return section, "chapitre" if niveau == "partie" else niveau

    def ajouter_bloc(self, code, nom="", pk_partie=None):
        """Ajoute un chapitre type à la fin, avec son texte d'exemple."""
        if code not in CHAPITRES:
            raise ErreurPlan(_("Chapitre type inconnu."))
        _libelle, chapitre, sections = CHAPITRES[code]
        neuves = []
        for cle, titre, aide, texte in sections:
            s = self.neuve(_(titre) if titre else "", cle=f"b-{cle}", aide=_(aide), trame=texte)
            if not self.est_modele:
                s.contenu = texte.replace("{client}", self.proprietaire.client.nom).replace("{societe}", _societe())
            neuves.append(s)
        if not self.parties:
            self.parties.append(Partie(""))
        self.parties[-1].chapitres.append(Chapitre(_(chapitre), neuves))
        return neuves[0]


def _societe():
    from config.theme import societe_nom
    return societe_nom()
