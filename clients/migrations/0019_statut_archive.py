"""Statut « Archivé », séparé d'« Ancien client ».

Jusqu'ici « Ancien client » valait archivage : les fiches concernées deviennent « Archivé » et
restent donc à la même place.
"""
from django.db import migrations, models


def archiver(apps, schema_editor):
    apps.get_model("clients", "Client").objects.filter(statut="ancien").update(statut="archive")


def desarchiver(apps, schema_editor):
    apps.get_model("clients", "Client").objects.filter(statut="archive").update(statut="ancien")


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0018_grille_particuliers_entreprises"),
    ]

    operations = [
        migrations.AlterField(
            model_name="client",
            name="statut",
            field=models.CharField(
                choices=[("suspect", "Suspect"), ("prospect", "Prospect"), ("client", "Client"),
                         ("ancien", "Ancien client"), ("archive", "Archivé")],
                default="prospect", max_length=10),
        ),
        migrations.RunPython(archiver, desarchiver),
    ]
