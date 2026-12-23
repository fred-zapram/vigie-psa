from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0013_carbone_portail"),
    ]

    # Clients déjà enregistrés : False (dossier créé au premier fichier, ou par clients_dossiers --existants).
    # Clients créés ensuite : True.
    operations = [
        migrations.AddField(
            model_name="client",
            name="dossier_a_creer",
            field=models.BooleanField(default=False, editable=False, verbose_name="dossier à créer"),
        ),
        migrations.AlterField(
            model_name="client",
            name="dossier_a_creer",
            field=models.BooleanField(default=True, editable=False, verbose_name="dossier à créer"),
        ),
    ]
