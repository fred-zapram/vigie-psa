import re

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from aide import rendu
from integrations import registre


class CentreAideTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.agent = User.objects.create_user("agent", password="x", is_staff=True)
        cls.client_portail = User.objects.create_user("client", password="x")

    def setUp(self):
        self.client.force_login(self.agent)

    def test_sommaire_liste_tous_les_articles(self):
        reponse = self.client.get(reverse("aide"))
        self.assertEqual(reponse.status_code, 200)
        for chemin in rendu.chemins():
            self.assertContains(reponse, reverse("aide_guide", args=[chemin]))

    def test_chaque_article_s_affiche_et_ses_liens_internes_existent(self):
        import re
        for chemin in rendu.chemins():
            with self.subTest(chemin):
                reponse = self.client.get(reverse("aide_guide", args=[chemin]))
                self.assertEqual(reponse.status_code, 200)
                a = rendu.article(chemin)
                self.assertTrue(a.titre and a.titre != chemin.rsplit("/", 1)[-1], "titre « # » manquant")
                for cible in re.findall(r'href="/aide/([^"#]+)/(?:#[^"]*)?"', a.html):
                    self.assertIsNotNone(rendu.article(cible), f"lien cassé vers {cible}")

    def test_lien_markdown_devient_lien_du_centre(self):
        a = rendu.article("installation/README")
        self.assertIn('href="/aide/installation/docker-compose/"', a.html)
        self.assertIn('href="/aide/identite/"', a.html)
        self.assertNotIn(".md\"", a.html)

    def test_bloc_de_code_dans_une_liste(self):
        html = rendu.article("integrations/README").html
        self.assertIn("<pre><code>sudo psa-secrets ajouter INTEGRATION_PENNYLANE_JETON", html)
        self.assertNotIn("```", html)
        for chemin in rendu.chemins():
            self.assertNotIn("```", rendu.article(chemin).html, chemin)

    def test_recherche_sans_accents(self):
        reponse = self.client.get(reverse("aide"), {"q": "secrets chiffres"})
        self.assertContains(reponse, reverse("aide_guide", args=["secrets"]))
        vide = self.client.get(reverse("aide"), {"q": "zzzintrouvablezzz"})
        self.assertContains(vide, "Aucun guide")

    def test_chemin_hors_de_docs_refuse(self):
        for chemin in ("../README", "..%2FREADME", "installation/../../manage", "inconnu"):
            self.assertEqual(self.client.get(f"/aide/{chemin}/").status_code, 404, chemin)
        self.assertIsNone(rendu.article("../README"))

    def test_reserve_a_l_equipe(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("aide")).status_code, 302)
        self.client.force_login(self.client_portail)
        self.assertEqual(self.client.get(reverse("aide")).status_code, 302)

    def test_chaque_connecteur_a_sa_fiche_a_jour(self):
        from django.core.management import call_command
        call_command("aide_fiches", verifier=True, stdout=open("/dev/null", "w"))
        for c in registre.classes():
            if c.__module__.startswith("integrations_"):
                with self.subTest(c.code):
                    self.assertTrue(rendu.url_article(c().article), f"pas de guide pour {c.code}")

    def test_sommaire_du_depot_cite_chaque_guide(self):
        sommaire = (rendu.RACINE / "README.md").read_text(encoding="utf-8")
        for chemin in rendu.chemins():
            self.assertIn(f"({chemin}.md)", sommaire, f"{chemin}.md absent de docs/README.md")

    def test_guides_sans_numero_de_version_fige(self):
        """Un numéro écrit dans une commande vieillit : les guides prennent la dernière version publiée."""
        fige = re.compile(r"(--branch |checkout |vigie-psa:)v?\d+\.\d+")
        for f in [settings.BASE_DIR / "README.md", *(settings.BASE_DIR / "docs").rglob("*.md")]:
            if f.name != "developpement.md":  # exemple des étiquettes d'image publiées
                self.assertIsNone(fige.search(f.read_text(encoding="utf-8")), f"Version figée dans {f}")

    def test_bulles_de_l_assistant_pointent_vers_un_guide(self):
        from installation.catalogue import ETAPES
        for e in ETAPES:
            self.assertTrue(rendu.url_article(e.article), e.code)
            for q in e.questions:
                self.assertTrue(q.bulle and rendu.url_article(q.article), q.code)
                for c in q.choix:
                    a = rendu.article(c.article or q.article)
                    if c.ancre:
                        self.assertIn(c.ancre, [ancre for ancre, _t in a.plan], f"{q.code}/{c.code}")
        admin = User.objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(admin)
        reponse = self.client.get(reverse("installation_etape", args=["identite"]))
        self.assertContains(reponse, 'class="aide-bulle"')
        self.assertContains(reponse, "/aide/identite/#authentik-recommande")
        self.assertContains(reponse, "/aide/connexion-locale/")

    def test_ecran_d_un_connecteur_renvoie_a_son_guide(self):
        admin = User.objects.create_superuser("admin2", "b@example.com", "x")
        self.client.force_login(admin)
        reponse = self.client.get(reverse("integration", args=["pennylane"]))
        self.assertContains(reponse, "/aide/integrations/pennylane/")
        self.assertContains(reponse, "/aide/integrations/README/#poser-un-secret")


class BullesAideSansCollisionTests(TestCase):
    """Les bulles d'aide ne doivent pas réutiliser les classes .bulle / .bulle-corps
    du fil des tickets : sinon le texte des messages s'affiche en carte flottante."""

    def test_css_global_ne_redefinit_pas_les_bulles_du_fil(self):
        import re
        from pathlib import Path
        from django.conf import settings
        css = (Path(settings.BASE_DIR) / "static" / "zapram" / "crm.css").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"(^|[\s,}])\.bulle(-corps|--[a-z-]+)?[\s{:\[>,.]", css, re.M))
