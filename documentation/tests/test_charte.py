import io
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from pypdf import PdfReader

from clients.models import Client
from documentation import generation, pdf_charte, rendu
from documentation.models import Documentation, ModeleDocumentation


class CharteTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("camille", password="x"))
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client", categorie="pme")
        self.doc = Documentation.pour(self.ferme, ModeleDocumentation.objects.get(nom="Essentielle"))
        s = self.doc.sections.first()
        s.contenu = "Box : {{secret:box_admin}}, contrat [[numéro de contrat]]"
        s.save()

    def test_manques(self):
        self.assertEqual(rendu.manques("[[ip]] x [[modèle]] [[ip]]"), ["ip", "modèle"])

    def test_onglet_a_completer(self):
        r = self.client.get(f"/documentation/{self.ferme.pk}/a-completer/")
        self.assertContains(r, "numéro de contrat")
        self.assertEqual((r.context["nb_zones"], len(r.context["vides"])), (1, 10))

    def test_a_completer_sans_documentation(self):
        autre = Client.objects.create(nom="Autre", statut="client")
        self.assertRedirects(self.client.get(f"/documentation/{autre.pk}/a-completer/"), f"/documentation/{autre.pk}/")
        self.assertEqual(self.client.get(f"/documentation/{autre.pk}/pdf-sans-secrets/").status_code, 404)

    def test_pdf_sans_secrets(self):
        r = self.client.get(f"/documentation/{self.ferme.pk}/pdf-sans-secrets/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        texte = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
        self.assertIn("Ferme des Trois Chênes", texte)
        self.assertIn("gardé dans 1Password", texte)
        self.assertNotIn("box_admin", texte)
        self.assertIn("Informations manquantes", texte)

    def test_version_finale_sans_liste_des_manques(self):
        self.assertNotIn("Informations manquantes", pdf_charte.source(self.doc, finale=True))
        self.assertIn("Section à rédiger", pdf_charte.source(self.doc, finale=True, garder_vides=True))

    def test_page_de_presentation_seulement_avec_un_theme(self):
        self.assertNotIn("\\customintro", generation.tex(self.doc))
        # Thème simulé : le dépôt public n'a pas de thème maison avec une identité LaTeX.
        with mock.patch.object(generation, "dossier_latex", return_value=Path("/themes/maison/latex")):
            self.assertIn("\\customintro", generation.tex(self.doc))

    def test_modele_conseille_selon_les_donnees_et_le_lecteur(self):
        def nom(*reponses):
            return ModeleDocumentation.conseille(self.ferme, *reponses).nom
        self.assertEqual(nom(), "Complète")
        self.assertEqual(nom("sensible", ""), "Cartographie et sécurité")
        self.assertEqual(nom("courante", "simple"), "Essentielle")
        neuf = Client.objects.create(nom="Neuf", statut="client")
        r = self.client.get(f"/documentation/{neuf.pk}/?donnees=sensible&niveau=inconnu")
        self.assertEqual((r.context["conseille"].nom, r.context["niveau"]), ("Cartographie et sécurité", ""))
