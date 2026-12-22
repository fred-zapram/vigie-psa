"""Un modèle dit à quelles données et à quel lecteur il convient ; les modèles de départ sont renseignés."""
from django.db import migrations, models
from django.utils import translation
from django.utils.translation import gettext

TRAITS = {  # modèle de départ -> (données, lecteur)
    "Essentielle": ("courante", "simple"),
    "Particulier": ("courante", "simple"),
    "SI hébergé": ("", "technique"),
    "Infogérance par fiches": ("", "technique"),
    "Cartographie et sécurité": ("sensible", "technique"),
}


def renseigner(apps, schema_editor):
    Modele = apps.get_model("documentation", "ModeleDocumentation")
    for nom, (sensibilite, niveau) in TRAITS.items():
        with translation.override("en"):  # installation en anglais : les modèles de départ y sont traduits
            noms = {nom, gettext(nom)}
        Modele.objects.filter(nom__in=noms).update(sensibilite=sensibilite, niveau=niveau)


class Migration(migrations.Migration):

    dependencies = [
        ("documentation", "0005_modeles_de_depart"),
    ]

    operations = [
        migrations.AddField(
            model_name="modeledocumentation",
            name="niveau",
            field=models.CharField(
                blank=True,
                choices=[
                    ("simple", "Lecteur non technique"),
                    ("technique", "Lecteur technique"),
                ],
                max_length=10,
                verbose_name="niveau du lecteur",
            ),
        ),
        migrations.AddField(
            model_name="modeledocumentation",
            name="sensibilite",
            field=models.CharField(
                blank=True,
                choices=[
                    ("courante", "Données courantes"),
                    ("sensible", "Données sensibles"),
                ],
                max_length=10,
                verbose_name="données du client",
            ),
        ),
        migrations.RunPython(renseigner, migrations.RunPython.noop),
    ]
