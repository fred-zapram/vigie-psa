"""Réunit les deux branches de migrations du support : tickets à qualifier et références
TKTAAMMNNN (0009 à 0011), note privée du ticket (0009_note_privee, 0010_reprise_notes_internes,
venues du logiciel libre). Les noms d'origine sont gardés pour qu'une installation qui a déjà
appliqué l'une des branches ne rejoue rien."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("support", "0010_reprise_notes_internes"),
        ("support", "0011_references_tickets_existants"),
    ]

    operations = []
