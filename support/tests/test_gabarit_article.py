"""Gabarit commun des articles d'aide : logos, niveau TLP, Markdown, modèles de départ."""
import re
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from clients.models import LogoClient
from support import export_aide, gabarit_article, markdown_article
from support.models import Article, ImageArticle, InvitationPortail
from support.oidc import relier_contact

from .outils import donnees
from .test_images_articles import data, fichier

HOTE = {"HTTP_HOST": "support.exemple.fr"}


def plat(html):
    return re.sub(r"\s+", "", html)


class MarkdownTests(SimpleTestCase):
    def rendu(self, source):
        return plat(markdown_article.en_html(source))

    def test_liste_sans_ligne_vide_et_retrait_de_deux_espaces(self):
        self.assertEqual(self.rendu("Il faut :\n- un\n  - deux\n- trois\n"),
                         "<p>Ilfaut:</p><ul><li>un<ul><li>deux</li></ul></li><li>trois</li></ul>")

    def test_etapes_avec_puces_puis_titre(self):
        html = self.rendu("1. Un\n   - a\n   - b\n2. Deux\n## Fin\nTexte")
        self.assertEqual(html, "<ol><li>Un<ul><li>a</li><li>b</li></ul></li><li>Deux</li></ol><h2>Fin</h2><p>Texte</p>")

    def test_code_dans_une_etape_et_hors_liste(self):
        html = markdown_article.en_html("1. Lancez :\n   ```bash\n   - pas une liste\n   ```\n2. Fin\n\n```\n- x\n```")
        self.assertIn("<pre><code>- pas une liste\n</code></pre>", html)
        self.assertIn("<pre><code>- x\n</code></pre>", html)
        self.assertEqual((html.count("<ol>"), html.count("<ul>"), html.count("<li>")), (1, 0, 2))

    def test_tableau_et_filet(self):
        html = markdown_article.en_html("| a | b |\n| - | - |\n| 1 | 2 |\n\n* * *\n")
        self.assertIn("<td>1</td>", html)
        self.assertIn("<hr", html)


@override_settings(ALLOWED_HOSTS=["app.exemple.fr", "support.exemple.fr", "testserver"])
class GabaritTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)

    def article(self, *clients, **champs):
        a = Article.objects.create(**{"titre": "Guide", "contenu": "Texte", "statut": "publie",
                                      "visibilite": "certains" if clients else "clients", **champs})
        a.clients.set(clients)
        return a

    def logo(self, client):
        return LogoClient.objects.create(client=client, type_mime="image/png", contenu=fichier())

    def portail(self, contact):
        u = User.objects.create_user("ak-1", email=contact.email)
        InvitationPortail.objects.create(contact=contact, envoyee_le=timezone.now())
        self.client.force_login(u)
        relier_contact(u)

    # --- Logo du client --------------------------------------------------------------------------------

    def envoyer_logo(self, **champs):
        return self.client.post(f"/clients/{self.pro.pk}/modifier/", {
            "categorie": "pme", "statut": "client", "nom": self.pro.nom, "code": self.pro.code, **champs})

    def test_logo_ajoute_remplace_puis_retire(self):
        r = self.envoyer_logo(logo=SimpleUploadedFile("l.png", fichier(taille=(1200, 600))))
        self.assertEqual(r.status_code, 302)
        logo = LogoClient.objects.get(client=self.pro)
        self.assertIn(logo.source, self.client.get(f"/clients/{self.pro.pk}/modifier/").content.decode())
        self.envoyer_logo()  # sans fichier : inchangé
        self.envoyer_logo(logo=SimpleUploadedFile("l.jpg", fichier("JPEG")))
        self.assertEqual(LogoClient.objects.get(client=self.pro).type_mime, "image/jpeg")
        self.envoyer_logo(**{"logo-clear": "on"})
        self.assertFalse(LogoClient.objects.exists())

    def test_logo_refuse(self):
        for faux in (b"<svg xmlns='http://www.w3.org/2000/svg'/>", fichier("GIF")):
            self.assertContains(self.envoyer_logo(logo=SimpleUploadedFile("l.png", faux)), "Logo refusé")
        self.assertFalse(LogoClient.objects.exists())

    def test_logo_seulement_si_un_seul_destinataire(self):
        self.logo(self.pro)
        for clients, attendu in (((self.pro,), True), ((self.pro, self.part), False), ((), False), ((self.part,), False)):
            with self.subTest(clients=clients):
                self.assertEqual(bool(gabarit_article.entete(self.article(*clients))["logo_client"]), attendu)
        a = self.article(self.pro, visibilite="interne")
        self.assertIsNone(gabarit_article.entete(a)["logo_client"])

    # --- En-tête : portail, aperçu, PDF ------------------------------------------------------------------

    def test_portail(self):
        logo = self.logo(self.pro)
        prive, commun = self.article(self.pro, titre="Privé"), self.article(titre="Commun")
        self.portail(self.sophie)
        r = self.client.get(f"/aide/{prive.slug}/", **HOTE)
        self.assertContains(r, logo.source)
        self.assertContains(r, "TLP:AMBER<")
        self.assertContains(r, f"/aide/{prive.slug}/pdf/")
        r = self.client.get(f"/aide/{commun.slug}/", **HOTE)
        self.assertNotContains(r, "data:image")
        self.assertContains(r, "TLP:GREEN")

    def test_apercu(self):
        logo = self.logo(self.pro)
        r = self.client.post("/support/aide/apercu/", {
            "titre": "<b>Wi-Fi</b>", "format": "md", "contenu": "## Un\n<script>x</script>", "visibilite": "certains",
            "clients": [self.pro.pk], "rubrique": "x"}).json()
        self.assertIn("&lt;b&gt;Wi-Fi", r["entete"])
        self.assertIn(logo.source, r["entete"])
        self.assertEqual((plat(r["html"]), r["nettoye"]), ("<h2>Un</h2>", True))
        r = self.client.post("/support/aide/apercu/", {"format": "texte", "contenu": "a <b>", "visibilite": "interne"}).json()
        self.assertIn("a &lt;b&gt;", r["html"])
        self.assertIn("TLP:AMBER+STRICT", r["entete"])

    def test_pdf(self):
        logo = self.logo(self.pro)
        a, b = self.article(self.pro), self.article()
        with mock.patch.object(export_aide, "render_to_string", wraps=export_aide.render_to_string) as rendu:
            self.assertTrue(export_aide.pdf_articles([a], interne=False).startswith(b"%PDF"))
            contexte = rendu.call_args[0][1]
            self.assertEqual((contexte["logo_client"], contexte["tlp"]["nom"]), (logo, "TLP:AMBER"))
            export_aide.pdf_articles([b, a])
            contexte = rendu.call_args[0][1]
            self.assertEqual((contexte["logo_client"], contexte["tlp"]["nom"]), (None, "TLP:AMBER"))

    # --- Markdown ----------------------------------------------------------------------------------------

    def test_article_markdown_avec_image(self):
        r = self.client.post("/support/aide/nouveau/", {
            "titre": "Guide", "format": "md", "statut": "publie", "visibilite": "clients",
            "contenu": f"## Étape\n\n![Écran]({data(fichier())})\n\n![Perdue](images/x.png)"}, follow=True)
        self.assertContains(r, "1 image n&#x27;a pas pu être reprise")
        a, image = Article.objects.get(), ImageArticle.objects.get()
        self.assertEqual(list(a.images.all()), [image])
        self.assertIn(f"![Écran]({image.adresse})", a.contenu)
        self.assertIn(f'src="{image.adresse}"', a.contenu_html())
        self.assertEqual(a.texte_brut().split("\n")[0], "Étape")
        self.assertIn(f"![Écran](images/{image.nom_fichier})", export_aide.markdown_article(a))
        self.assertTrue(export_aide.pdf_articles([a]).startswith(b"%PDF"))

    def test_markdown_nettoye_a_l_affichage(self):
        a = self.article(format="md", contenu='<img src=x onerror=alert(1)>[a](javascript:alert(1)) **ok**')
        self.assertNotIn("alert", a.contenu_html())
        self.assertIn("<strong>ok</strong>", a.contenu_html())

    def test_modeles_proposes_pour_un_nouvel_article_seulement(self):
        self.assertContains(self.client.get("/support/aide/nouveau/"), "data-kb-modele=", count=3)
        self.assertNotContains(self.client.get(f"/support/aide/{self.article().pk}/"), "data-kb-modele=")
        for modele in gabarit_article.modeles():
            self.assertIn("<h2>", markdown_article.en_html(modele["contenu"]))
