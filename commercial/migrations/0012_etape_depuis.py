import django.utils.timezone
from django.db import migrations, models


def reprendre(apps, schema_editor):
    """Le changement d'étape n'était pas daté : la dernière modification de l'affaire sert de départ.
    L'étape a pu changer avant, jamais après, donc l'ancienneté affichée n'est pas exagérée."""
    Opportunite = apps.get_model("commercial", "Opportunite")
    for pk, modifie_le in Opportunite.objects.values_list("pk", "modifie_le"):
        Opportunite.objects.filter(pk=pk).update(etape_depuis=django.utils.timezone.localtime(modifie_le).date())


class Migration(migrations.Migration):
    dependencies = [("commercial", "0011_ligne_deplacement")]
    operations = [
        migrations.AddField(
            model_name="opportunite", name="etape_depuis",
            field=models.DateField(default=django.utils.timezone.localdate, editable=False,
                                   verbose_name="à cette étape depuis")),
        migrations.RunPython(reprendre, migrations.RunPython.noop),
    ]
