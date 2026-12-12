"""Renommage des tickets existants : TKT-0042 / ASK-0042 → TKT + AAMM de création + numéro (TKT2612042).

Le numéro (compteur global) ne change pas : les adresses /support/42/ et les fils de mails restent
valides, les anciennes références sont toujours reconnues (support.models.REF_TICKET).
"""
from django.db import migrations
from django.utils import timezone


def renommer(apps, schema_editor):
    Ticket = apps.get_model("support", "Ticket")
    for t in Ticket.objects.all().only("pk", "numero", "cree_le").iterator():
        ref = f"TKT{timezone.localtime(t.cree_le):%y%m}{t.numero:03d}"
        Ticket.objects.filter(pk=t.pk).update(ref=ref)


def revenir(apps, schema_editor):
    apps.get_model("support", "Ticket").objects.update(ref="")


class Migration(migrations.Migration):
    dependencies = [("support", "0010_references_aamm")]
    operations = [migrations.RunPython(renommer, revenir)]
