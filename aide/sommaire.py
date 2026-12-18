"""Sommaire du centre d'aide : dans quel ordre et sous quelle rubrique ranger les articles de docs/.

Un article = un fichier Markdown de docs/ ; son titre est son premier titre « # », son résumé son
premier paragraphe. Un fichier absent de ce sommaire reste lisible : il se range sous « Autres ».
Les fiches de docs/integrations/ se rangent toutes seules sous « Intégrations ».
"""
from django.utils.translation import gettext_lazy as _

RUBRIQUES = (
    ("demarrer", _("Démarrer"), _("Installer Vigie PSA et faire les premiers réglages."), (
        "demarrage/essai-rapide", "installation/README", "installation/docker-compose", "installation/coolify",
        "installation/vm-sans-conteneur", "installation/kubernetes", "demarrage/premiers-pas",
    )),
    ("assistant", _("Assistant et services"), _("Chaque étape de l'assistant d'installation, et les services à brancher."), (
        "installation/assistant", "reglages/societe-et-charte", "identite", "connexion-locale", "reglages/proxy",
        "reglages/mail", "reglages/agenda-et-rendez-vous", "reglages/fichiers", "reglages/options",
    )),
    ("integrations", _("Intégrations"), _("Une fiche pas à pas par connecteur de Réglages › Intégrations."), (
        "integrations/README",
    )),
    ("exploiter", _("Régler et exploiter"), _("Variables, secrets, sauvegardes, mises à jour."), (
        "configuration", "secrets", "exploitation", "mises-a-jour", "langues",
    )),
    ("metier", _("Fonctionnement"), _("Ce que fait le logiciel, écran par écran."), (
        "fonctionnalites", "contrats-recurrents", "reprise-dolibarr", "developpement",
    )),
)
AUTRES = ("autres", _("Autres"), "", ())
