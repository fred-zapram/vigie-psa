"""Export du ticket entier : PDF serveur et Markdown pour une IA, version client ou complète."""
from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from droits.models import GroupeAuthentik
from support import export, services
from support.models import Message, SaisieTemps

from .outils import donnees


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ExportTicketTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.lea = User.objects.create_user("lea", first_name="Léa", last_name="Morel", is_staff=True)
        GroupeAuthentik.objects.get(nom="IT").membres.add(self.lea)
        self.t = services.creer_ticket(sujet="Imprimante hors ligne", description="L'imprimante du 2e ne répond plus.",
                                       client=self.pro, demandeur=self.sophie, assigne=self.lea,
                                       canal="mail", notifier=False)
        services.repondre(self.t, texte="Pouvez-vous la redémarrer ?", auteur=self.lea)
        # Ancienne note interne du fil, puis note privée (où vont désormais les notes).
        Message.objects.create(ticket=self.t, type=Message.Type.NOTE, auteur=self.lea,
                               texte="Pilote HP à réinstaller, mot de passe admin dans le coffre.")
        services.repondre(self.t, texte="Code Wi-Fi : SECRET-123", auteur=self.lea, interne=True)
        SaisieTemps.objects.create(ticket=self.t, intervenant=self.lea, duree_reelle_min=20, description="Diagnostic")
        self.client.force_login(self.lea)

    def test_markdown_client_sans_notes_internes(self):
        md = export.markdown_ticket(self.t, "client")
        self.assertIn(f"# {self.t.reference} · Imprimante hors ligne", md)
        self.assertIn("> L'imprimante du 2e ne répond plus.", md)
        self.assertIn("> Pouvez-vous la redémarrer ?", md)
        self.assertNotIn("Pilote HP", md)
        self.assertNotIn("SECRET-123", md)
        self.assertNotIn("Diagnostic", md)
        # La description n'est pas répétée dans le fil.
        self.assertEqual(md.count("L'imprimante du 2e ne répond plus."), 1)

    def test_markdown_complet_avec_note_privee_et_temps(self):
        md = export.markdown_ticket(self.t, "complete")
        self.assertIn("Pilote HP", md)
        self.assertIn("> Code Wi-Fi : SECRET-123", md)
        self.assertIn("> ▸ ", md)
        self.assertIn("| Diagnostic |", md)
        self.assertIn("ne le transmettez pas au client", md)

    def test_telechargement_pdf_et_md(self):
        r = self.client.get(f"/support/{self.t.numero}/export/pdf/?version=client")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(f'{self.t.reference}-imprimante-hors-ligne.pdf', r["Content-Disposition"])
        r = self.client.get(f"/support/{self.t.numero}/export/md/?version=complete")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/markdown", r["Content-Type"])
        self.assertIn("-complet.md", r["Content-Disposition"])
        self.assertIn("SECRET-123", r.content.decode())

    def test_html_du_pdf_client_ne_contient_pas_les_notes(self):
        html = export.html_ticket(self.t, "client")
        self.assertIn("Pouvez-vous la redémarrer ?", html)
        self.assertNotIn("SECRET-123", html)
        self.assertNotIn("Pilote HP", html)
        complet = export.html_ticket(self.t, "complete")
        self.assertIn("SECRET-123", complet)
        self.assertIn("Version complète", complet)

    def test_version_ou_format_inconnu(self):
        self.assertEqual(self.client.get(f"/support/{self.t.numero}/export/pdf/?version=tout").status_code, 404)
        self.assertEqual(self.client.get(f"/support/{self.t.numero}/export/docx/").status_code, 404)

    def test_menu_sur_la_fiche(self):
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertContains(r, f"/support/{self.t.numero}/export/pdf/?version=client")
        self.assertContains(r, f"/support/{self.t.numero}/export/md/?version=complete")

    def test_reserve_a_l_equipe(self):
        self.client.logout()
        r = self.client.get(f"/support/{self.t.numero}/export/pdf/")
        self.assertEqual(r.status_code, 302)
