from django.core.management.base import BaseCommand, CommandError

from aide import fiches


class Command(BaseCommand):
    help = ("Réécrit le bloc « Fiche technique » des fiches d'intégration (docs/integrations/) d'après les "
            "connecteurs. --verifier : n'écrit rien, échoue si une fiche manque ou n'est pas à jour.")

    def add_arguments(self, parser):
        parser.add_argument("--verifier", action="store_true")

    def handle(self, *args, **options):
        ecarts = []
        for classe, fichier in fiches.fiches():
            if not fichier.is_file():
                ecarts.append(f"{fichier.name} manque")
                continue
            texte = fichier.read_text(encoding="utf-8")
            nouveau = fiches.a_jour(texte, classe)
            if nouveau != texte:
                ecarts.append(f"{fichier.name} n'est pas à jour")
                if not options["verifier"] :
                    fichier.write_text(nouveau, encoding="utf-8")
        if options["verifier"] and ecarts:
            raise CommandError("Fiches d'intégration : " + " ; ".join(ecarts) + ". Lancer : python manage.py aide_fiches")
        self.stdout.write("Fiches à jour." if not ecarts else "\n".join(ecarts))
