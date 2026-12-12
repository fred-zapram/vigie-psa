from django.core.management import call_command
from django.db import migrations


def creer(apps, schema_editor):
    """Table du cache partagé (réglage CACHES) : compteurs de limitation, jetons d'API."""
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


def retirer(apps, schema_editor):
    schema_editor.execute("DROP TABLE IF EXISTS psa_cache")


class Migration(migrations.Migration):
    dependencies = [("comptes", "0003_plusieurs_methodes")]
    operations = [migrations.RunPython(creer, retirer)]
