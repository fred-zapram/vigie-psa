import re

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from aide import rendu
from config.version import VERSION


class VersionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.agent = User.objects.create_user("agent", password="x", is_staff=True)

    def setUp(self):
        self.client.force_login(self.agent)

    def test_version_concorde_avec_le_journal(self):
        journal = (settings.BASE_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
        publiee = re.search(r"^## \[(\d+\.\d+\.\d+)\]", journal, re.M)
        self.assertEqual(publiee.group(1), VERSION,
                         "config/version.py et la dernière section publiée du CHANGELOG doivent concorder")
        self.assertIn(f"[{VERSION}]: ", journal, "lien de comparaison de la version manquant en bas du CHANGELOG")

    def test_version_en_bas_du_menu_et_dans_le_menu_plus(self):
        page = self.client.get(reverse("accueil")).content.decode()
        menu = page.split('class="barre-signature"', 1)[1].split("</div>", 1)[0]
        self.assertIn(f"v{VERSION}", menu)
        self.assertIn(f'href="{reverse("aide_journal")}"', menu)
        self.assertIn('class="feuille-version"', page)
        self.assertIn('data-barre-poignee role="separator"', page)

    def test_journal_des_versions(self):
        reponse = self.client.get(reverse("aide_journal"))
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, f"Version installée : {VERSION}.")
        a = rendu.journal()
        publiees = [p for p in a.plan if p[0] != "non-publie"]  # « Non publié » rempli entre deux versions
        self.assertTrue(publiees[0][1].startswith(VERSION), a.plan[:2])  # la plus récente en premier
        self.assertIn('href="/aide/langues/"', a.html)  # lien vers docs/ : article du centre d'aide
        self.assertTrue(a.source.endswith("/blob/main/CHANGELOG.md"))

    def test_section_non_publiee_vide_masquee(self):
        source = "# J\n\n## [Non publié]\n\n## [9.9.9] - 2030-01-01\n\n- x\n"
        self.assertNotIn("Non publié", rendu._NON_PUBLIE_VIDE.sub("", source))
        pleine = "# J\n\n## [Non publié]\n\n- y\n\n## [9.9.9] - 2030-01-01\n"
        self.assertIn("Non publié", rendu._NON_PUBLIE_VIDE.sub("", pleine))

    def test_journal_reserve_a_l_equipe(self):
        self.client.logout()
        self.assertNotEqual(self.client.get(reverse("aide_journal")).status_code, 200)
