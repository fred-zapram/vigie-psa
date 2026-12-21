"""Les modèles de documentation de départ, à modifier ou retirer dans Documentation › Modèles.

Les documentations existantes suivaient toutes le plan complet : elles y sont rattachées, sans que
leur plan ni leurs textes changent.
"""
from django.db import migrations

from documentation import plan
from documentation.modeles_depart import MODELES, lignes


def creer(apps, schema_editor):
    Modele = apps.get_model("documentation", "ModeleDocumentation")
    Section = apps.get_model("documentation", "SectionModele")
    premier = None
    for i, m in enumerate(MODELES):
        modele, cree = Modele.objects.get_or_create(nom=m["nom"], defaults={
            "pour_qui": m["pour_qui"], "description": m["description"], "categories": m["categories"],
            "ordre": (i + 1) * 10})
        premier = premier or modele
        if cree:
            Section.objects.bulk_create([
                Section(modele=modele, cle=cle, partie=partie, chapitre=chapitre, titre=titre, aide=aide, ordre=n * 10,
                        contenu="" if cle in m.get("sans_trame", ()) else plan.trame(cle))
                for n, (cle, partie, chapitre, titre, aide) in enumerate(lignes(m))])
    apps.get_model("documentation", "Documentation").objects.filter(modele=None).update(modele=premier)


class Migration(migrations.Migration):
    dependencies = [("documentation", "0004_modeles_et_corbeille")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
