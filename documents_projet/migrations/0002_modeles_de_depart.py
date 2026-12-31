"""Les chapitrages de départ, à modifier ou retirer dans « Modèles de document »."""
from django.db import migrations

from documents_projet.modeles_depart import MODELES


def creer(apps, schema_editor):
    Modele = apps.get_model("documents_projet", "ModeleDocument")
    Section = apps.get_model("documents_projet", "SectionModeleDocument")
    for i, m in enumerate(MODELES):
        modele, cree = Modele.objects.get_or_create(nom=m["nom"], defaults={
            "pour_qui": m["pour_qui"], "tlp": m.get("tlp", "amber"), "ordre": (i + 1) * 10})
        if cree:
            Section.objects.bulk_create([
                Section(modele=modele, cle=cle, partie="", chapitre=chapitre, titre=titre, aide=aide, contenu=texte,
                        ordre=n * 10)
                for n, (cle, chapitre, titre, aide, texte) in enumerate(m["plan"])])


class Migration(migrations.Migration):
    dependencies = [("documents_projet", "0001_initial")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
