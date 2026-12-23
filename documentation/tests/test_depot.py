import io
from datetime import timedelta
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from pypdf import PdfReader

from clients.models import Client
from documentation import depot
from documentation.models import Documentation, ModeleDocumentation
from fichiers.kdrive import KDriveStorage


@override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                   KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="")
class DepotTests(TestCase):
    def setUp(self):
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes")
        self.doc = Documentation.pour(self.ferme, ModeleDocumentation.objects.get(nom="Essentielle"))

    def rediger(self, texte):
        s = self.doc.sections.first()
        s.contenu = texte
        s.save()

    def deposer(self, minutes=10):
        """Dépôts faits `minutes` plus tard : [(chemin, octets)]."""
        with mock.patch.object(KDriveStorage, "_requete") as requete, \
                mock.patch.object(depot.timezone, "now", return_value=timezone.now() + timedelta(minutes=minutes)):
            depot.deposer_les_pdf()
        return [a.args[1:3] for a in requete.call_args_list if a.args[0] == "PUT"]

    def test_depose_sans_secret_puis_attend_une_modification(self):
        self.rediger("Box : {{secret:box_admin}}")
        (chemin, octets), = self.deposer()
        code = self.ferme.code_client
        self.assertEqual(chemin, f"EXEMPLE/CLIENTS/{code}/Documentation permanente/"
                                 f"{code} - Documentation permanente - sans les secrets.pdf")
        texte = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(octets)).pages)
        self.assertIn("gardé dans 1Password", texte)
        self.assertNotIn("box_admin", texte)
        self.assertEqual(self.deposer(), [])
        self.rediger("Box remplacée")
        self.assertEqual(len(self.deposer()), 1)

    def test_rien_pendant_la_saisie_ni_sans_texte(self):
        self.assertEqual(self.deposer(), [])
        self.rediger("Box")
        self.assertEqual(self.deposer(minutes=1), [])

    def test_panne_retentee(self):
        self.rediger("Box")
        with mock.patch.object(depot, "CALME", timedelta(0)), mock.patch.object(depot.pdf_charte, "pdf", return_value=b"x"), \
                mock.patch.object(KDriveStorage, "_requete", side_effect=TimeoutError("délai")):
            with self.assertRaisesRegex(CommandError, "kDrive : délai"):
                call_command("documentation_deposer")
        self.assertEqual(len(self.deposer()), 1)
