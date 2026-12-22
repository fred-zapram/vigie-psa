"""Bloc « Fiche technique » des fiches d'intégration (docs/integrations/<code>.md).

Les réglages, secrets et synchronisations sont déclarés par chaque connecteur : ce bloc les recopie
dans la fiche, entre deux marques, pour que le guide ne dise jamais autre chose que le logiciel.
`python manage.py aide_fiches` le réécrit ; un test vérifie qu'il est à jour.
"""
import re

from django.utils import translation

from integrations import registre

from .rendu import RACINE

DEBUT = "<!-- fiche:debut : bloc écrit par `python manage.py aide_fiches`, ne pas le modifier à la main -->"
FIN = "<!-- fiche:fin -->"
MOTIF = re.compile(r"<!-- fiche:debut.*?<!-- fiche:fin -->", re.S)
SENS = {"entrant": "vers le PSA", "sortant": "vers le logiciel", "deux": "dans les deux sens"}
# Valeurs de départ tirées des réglages de l'installation : la fiche ne les recopie pas.
SELON_INSTALLATION = {("docuseal", "url"), ("docuseal", "url_psa"), ("docuseal", "repondre_a"),
                      ("annuaires", "entra_url_retour")}
TYPES = {"texte": "texte", "url": "adresse", "nombre": "nombre", "case": "case à cocher", "choix": "liste",
         "email": "e-mail"}


def _cellule(valeur):
    return re.sub(r"\s+", " ", str(valeur or "")).replace("|", "\\|").strip()


def _frequence(minutes):
    if not minutes:
        return "à la demande"
    if minutes % 1440 == 0:
        return "chaque jour" if minutes == 1440 else f"tous les {minutes // 1440} jours"
    if minutes % 60 == 0:
        return "toutes les heures" if minutes == 60 else f"toutes les {minutes // 60} heures"
    return f"toutes les {minutes} minutes"


def _defaut(champ, code=""):
    if (code, champ.code) in SELON_INSTALLATION:
        return "selon l'installation"
    if champ.type == "case":
        return "cochée" if champ.defaut else "décochée"
    if champ.type == "choix" and champ.defaut not in (None, ""):
        return _cellule(dict(champ.choix).get(champ.defaut, champ.defaut))
    return f"`{_cellule(champ.defaut)}`" if champ.defaut not in (None, "") else ""


def bloc(classe):
    """Le bloc Markdown de ce connecteur, en français."""
    with translation.override("fr"):
        c = classe()
        lignes = [DEBUT, "## Fiche technique", "",
                  f"Écran : *Réglages › Intégrations › {_cellule(c.nom)}*. Catégorie : {_cellule(c.categorie)}."
                  + (f" Éditeur : {_cellule(c.editeur)}." if c.editeur else "")
                  + (f" Site : <{c.site}>." if c.site else ""), ""]
        if c.champs:
            lignes += ["### Réglages à l'écran", "", "| Réglage | Type | Valeur de départ | Précision |",
                       "| --- | --- | --- | --- |"]
            for champ in c.champs:
                nom = f"**{_cellule(champ.libelle)}**" if champ.obligatoire else _cellule(champ.libelle)
                lignes.append(f"| {nom} | {TYPES.get(champ.type, champ.type)} | {_defaut(champ, c.code)} | {_cellule(champ.aide)} |")
            lignes += ["", "En gras : obligatoire avant d'activer.", ""]
        if c.secrets:
            lignes += ["### Clés et secrets", "", "| Secret | Variable du serveur | Obligatoire | Précision |",
                       "| --- | --- | --- | --- |"]
            for s in c.secrets:
                lignes.append(f"| {_cellule(s.libelle)} | `{classe.variable_secret(s)}` | "
                              f"{'oui' if s.obligatoire else 'non'} | {_cellule(s.aide)} |")
            lignes += ["", ("À coller à l'écran, dans « Clés et secrets », ou à poser sur le serveur : voir "
                            if any(s.saisie for s in c.secrets) else "À poser sur le serveur : voir ")
                       + "[Poser un secret](README.md#poser-un-secret).", ""]
        else:
            lignes += ["Aucun secret à fournir.", ""]
        if c.synchros:
            lignes += ["### Synchronisations", "", "| Synchronisation | Sens | Fréquence | Ce qu'elle fait |",
                       "| --- | --- | --- | --- |"]
            for s in c.synchros:
                lignes.append(f"| {_cellule(s.libelle)} | {SENS.get(s.sens, s.sens)} | {_frequence(s.intervalle)} | "
                              f"{_cellule(s.description)} |")
            lignes.append("")
        lignes.append(FIN)
        return "\n".join(lignes)


def fiches():
    """[(classe, fichier), …] : les connecteurs qui ont leur propre fiche (hors serveurs de fichiers)."""
    return [(classe, RACINE / "integrations" / f"{classe.code}.md")
            for classe in registre.classes()
            if classe.__module__.startswith("integrations_") and not classe.code.startswith("fichiers_")]


def a_jour(texte, classe):
    """Le texte de la fiche, avec son bloc technique remis à jour (ajouté à la fin s'il manque)."""
    nouveau = bloc(classe)
    if MOTIF.search(texte):
        return MOTIF.sub(lambda _m: nouveau, texte, count=1)
    return texte.rstrip("\n") + "\n\n" + nouveau + "\n"
