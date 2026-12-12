"""Renommage des projets existants : PRJ2026-001 → PRJ + AAMM de création + compteur global (PRJ2612001).

Le compteur suit l'ordre de création et ne repart jamais à zéro. L'ancien numéro est gardé dans
« ancien_numero » : la recherche le reconnaît toujours.
"""
import re

from django.db import migrations
from django.utils import timezone

NOUVEAU = re.compile(r"^PRJ\d{4}\d{3,}$")


def renommer(apps, schema_editor):
    Projet = apps.get_model("projets", "Projet")
    projets = list(Projet.objects.order_by("cree_le", "pk"))
    a_renommer = [p for p in projets if not NOUVEAU.match(p.numero or "")]
    if not a_renommer:
        return
    # Numéros provisoires d'abord : l'unicité ne doit jamais bloquer un échange de numéros.
    for p in a_renommer:
        Projet.objects.filter(pk=p.pk).update(numero=f"TMP-{p.pk}", ancien_numero=p.ancien_numero or p.numero)
    rang = max((int(p.numero[7:]) for p in projets if NOUVEAU.match(p.numero or "")), default=0)
    for p in a_renommer:
        rang += 1
        Projet.objects.filter(pk=p.pk).update(numero=f"PRJ{timezone.localtime(p.cree_le):%y%m}{rang:03d}")


def revenir(apps, schema_editor):
    Projet = apps.get_model("projets", "Projet")
    for p in Projet.objects.exclude(ancien_numero=""):
        Projet.objects.filter(pk=p.pk).update(numero=f"TMP-{p.pk}")
    for p in Projet.objects.exclude(ancien_numero=""):
        Projet.objects.filter(pk=p.pk).update(numero=p.ancien_numero, ancien_numero="")


class Migration(migrations.Migration):
    dependencies = [("projets", "0003_references_aamm")]
    operations = [migrations.RunPython(renommer, revenir)]
