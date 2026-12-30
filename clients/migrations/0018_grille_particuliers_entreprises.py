import django.core.validators
from django.db import migrations, models


def reprendre_les_prix(apps, schema_editor):
    """La grille était commune : les particuliers gardent le même prix jusqu'à ce qu'on le change."""
    apps.get_model("clients", "TrancheDeplacement").objects.update(prix_particulier=models.F("prix"))


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0017_temps_inclus"),
    ]

    operations = [
        migrations.AddField(
            model_name="tranchedeplacement",
            name="minimum_particulier_min",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text="Durée décomptée au moins pour une intervention sur place. Vide = règle habituelle.",
                null=True,
                verbose_name="minimum sur place, particuliers (min)",
            ),
        ),
        migrations.AddField(
            model_name="tranchedeplacement",
            name="prix_particulier",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Vide = sur devis.",
                max_digits=7,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
                verbose_name="prix particuliers TTC",
            ),
        ),
        migrations.RunPython(reprendre_les_prix, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="tranchedeplacement",
            name="prix",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                help_text="Vide = sur devis.",
                max_digits=7,
                null=True,
                validators=[django.core.validators.MinValueValidator(0)],
                verbose_name="prix entreprises HT",
            ),
        ),
    ]
