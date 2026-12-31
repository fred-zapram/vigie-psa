"""Base de connaissances : visibilité par client, HTML mis en forme collé (nettoyé), export PDF et Markdown."""
import io
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from clients.models import Client, Contact
from support import export_aide
from support.contenu_html import en_markdown, en_texte, nettoyer
from support.models import Article, CategorieArticle, InvitationPortail
from support.oidc import relier_contact

from .outils import donnees

HOTE = {"HTTP_HOST": "support.exemple.fr"}

PAGE_IA = """<!doctype html><html><head><title>Titre de la page</title>
<style>:root { --bleu: #0B3D91; } h2 { color: var(--bleu); position: fixed; } .encadre { border: 1px solid #ccc;
background: url(https://pisteur.exemple/x.png); padding: 8px; }</style>
<link rel="stylesheet" href="https://cdn.exemple/charte.css"></head>
<body><h2 onclick="alert(1)">Réinitialiser son mot de passe</h2>
<p class="encadre">Rendez-vous sur <a href="https://compte.exemple.fr">votre compte</a>
ou <a href="javascript:alert(2)">ici</a>.</p>
<script>document.cookie</script><iframe src="https://x.exemple"></iframe>
<form action="https://vol.exemple"><input name="mdp"></form>
<ul><li>Étape 1</li><li>Étape 2</li></ul>
<table><tr><th>Poste</th><th>Action</th></tr><tr><td>Mac</td><td>⌘ + Q</td></tr></table>
<img src="https://images.exemple/capture.png" onerror="alert(3)" alt="Capture">
<p style="color: #c00; z-index: 99; left: 0">Attention</p></body></html>"""


class NettoyageTests(TestCase):
    def test_liste_blanche_et_styles_recopies(self):
        propre = nettoyer(PAGE_IA)
        for interdit in ("<script", "<iframe", "<form", "<input", "onclick", "onerror", "javascript:", "position",
                         "z-index", "url(", "pisteur", "<style", "<link", "Titre de la page", "class="):
            self.assertNotIn(interdit, propre)
        # La feuille de style de la page est recopiée sur les éléments (variables CSS comprises).
        self.assertIn('<h2 style="color:#0B3D91">Réinitialiser son mot de passe</h2>', propre.replace(": ", ":"))
        self.assertIn("border:1px solid #ccc", propre.replace(": ", ":"))
        self.assertIn('href="https://compte.exemple.fr"', propre)
        self.assertIn('rel="noopener noreferrer nofollow"', propre)
        self.assertIn('<img src="https://images.exemple/capture.png" alt="Capture"', propre)
        self.assertIn("<td>⌘ + Q</td>", propre)
        self.assertIn("color:#c00", propre.replace(": ", ":"))

    def test_feuilles_distantes_jamais_chargees(self):
        """<link> et @import visent un vrai serveur local : il ne doit recevoir aucune requête."""
        recues = []

        class Serveur(BaseHTTPRequestHandler):
            def do_GET(self):
                recues.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/css")
                self.end_headers()
                self.wfile.write(b"p { color: red }")

            def log_message(self, *args):
                pass

        serveur = HTTPServer(("127.0.0.1", 0), Serveur)
        self.addCleanup(serveur.server_close)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        self.addCleanup(serveur.shutdown)
        url = f"http://127.0.0.1:{serveur.server_port}"
        propre = nettoyer(f'<link rel="stylesheet" href="{url}/lien.css">'
                          f'<style>@import url("{url}/import.css"); p {{ padding: 2px }}</style><p>Texte</p>')
        self.assertEqual(recues, [])
        self.assertEqual(propre.replace(": ", ":"), '<p style="padding:2px">Texte</p>')

    def test_option_css_inline_refusee_se_voit(self):
        """Une option retirée par une mise à jour de css_inline ne doit pas faire perdre les styles en silence."""
        with mock.patch("css_inline.CSSInliner", side_effect=TypeError("option inconnue")):
            with self.assertRaises(TypeError):
                nettoyer("<style>p { color: red }</style><p>Texte</p>")

    def test_texte_brut_et_markdown(self):
        propre = nettoyer(PAGE_IA)
        texte = en_texte(propre)
        self.assertIn("Réinitialiser son mot de passe\n\nRendez-vous sur votre compte ou ici.", texte)
        self.assertIn("- Étape 1\n- Étape 2", texte)
        self.assertNotIn("<", texte)
        md = en_markdown(propre)
        self.assertIn("## Réinitialiser son mot de passe", md)
        self.assertIn("[votre compte](https://compte.exemple.fr)", md)
        self.assertIn("- Étape 1", md)
        self.assertIn("| Poste | Action |", md)

    def test_html_vide(self):
        self.assertEqual(nettoyer("<script>alert(1)</script>"), "")
        self.assertEqual(nettoyer(""), "")


@override_settings(ALLOWED_HOSTS=["app.exemple.fr", "support.exemple.fr", "testserver"])
class VisibiliteTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.autre = Client.objects.create(nom="Boulangerie Rival", statut="client")
        self.tous = Article.objects.create(titre="Redémarrer la box", contenu="Débranchez.", statut="publie",
                                           mots_cles="internet")
        self.duval = Article.objects.create(titre="VPN de la menuiserie", contenu="Ouvrez FortiClient.",
                                            statut="publie", visibilite="certains", mots_cles="internet vpn")
        self.duval.clients.add(self.pro)
        self.rival = Article.objects.create(titre="Caisse de la boulangerie", contenu="Relancez la caisse.",
                                            statut="publie", visibilite="certains", mots_cles="internet caisse")
        self.rival.clients.add(self.autre)
        u = User.objects.create_user("ak-1", email="sophie@duval.fr")
        InvitationPortail.objects.create(contact=self.sophie, envoyee_le=timezone.now())
        self.client.force_login(u)
        self.acces = relier_contact(u)

    def test_publics(self):
        self.assertEqual(set(Article.publics()), {self.tous})
        self.assertEqual(set(Article.publics(self.acces)), {self.tous, self.duval})
        self.assertTrue(self.duval.visible_pour_client(self.pro))
        self.assertFalse(self.duval.visible_pour_client(self.autre))
        self.assertTrue(self.tous.visible_pour_client(None))

    def test_portail_ne_montre_que_les_articles_du_client(self):
        r = self.client.get("/aide/", **HOTE)
        self.assertContains(r, "VPN de la menuiserie")
        self.assertNotContains(r, "Caisse de la boulangerie")
        self.assertEqual(self.client.get(f"/aide/{self.rival.slug}/", **HOTE).status_code, 404)
        self.assertContains(self.client.get(f"/aide/{self.duval.slug}/", **HOTE), "FortiClient")
        titres = [a["titre"] for a in self.client.get("/aide/suggestions/?q=internet", **HOTE).json()["articles"]]
        self.assertIn("VPN de la menuiserie", titres)
        self.assertNotIn("Caisse de la boulangerie", titres)

    def test_pdf_du_portail(self):
        r = self.client.get(f"/aide/{self.duval.slug}/pdf/", **HOTE)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(f"/aide/{self.rival.slug}/pdf/", **HOTE).status_code, 404)

    def test_article_html_affiche_nettoye_sur_le_portail(self):
        # Même enregistré sans passer par le formulaire (admin, import), le HTML est nettoyé à l'affichage.
        a = Article.objects.create(titre="Guide HTML", statut="publie", format="html",
                                   contenu='<h2>Titre</h2><script>alert(1)</script><p onclick="x()">Texte</p>')
        r = self.client.get(f"/aide/{a.slug}/", **HOTE)
        self.assertContains(r, '<div class="article-html"><h2>Titre</h2><p>Texte</p></div>', html=False)
        self.assertNotContains(r, "alert(1)")

    def test_article_texte_en_paragraphes(self):
        r = self.client.get(f"/aide/{self.tous.slug}/", **HOTE)
        self.assertContains(r, "<p>Débranchez.</p>", html=False)
        a = Article.objects.create(titre="Chevrons", statut="publie", contenu="<b>pas du HTML</b>")
        self.assertContains(self.client.get(f"/aide/{a.slug}/", **HOTE), "&lt;b&gt;pas du HTML&lt;/b&gt;")


class EcranTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)
        self.rubrique = CategorieArticle.objects.create(nom="Messagerie")

    def poster(self, **champs):
        donnees_form = {"titre": "Configurer Outlook", "rubrique": self.rubrique.pk, "resume": "", "format": "texte",
                        "contenu": "Ouvrez Outlook.", "mots_cles": "", "statut": "publie", "visibilite": "clients"}
        donnees_form.update(champs)
        return self.client.post("/support/aide/nouveau/", donnees_form)

    def test_coller_du_html(self):
        r = self.poster(format="html", contenu=PAGE_IA)
        self.assertRedirects(r, "/support/aide/", fetch_redirect_response=False)
        a = Article.objects.get()
        self.assertEqual(a.format, "html")
        self.assertNotIn("<script", a.contenu)
        self.assertIn("Réinitialiser son mot de passe", a.contenu)
        # L'auteur est prévenu que des éléments ont été retirés.
        r = self.client.get("/support/aide/")
        self.assertContains(r, "ont été retirés.")
        self.assertContains(r, "HTML")

    def test_certains_clients_exige_un_client(self):
        r = self.poster(visibilite="certains")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Choisissez au moins un client")
        self.poster(visibilite="certains", clients=[self.pro.pk])
        self.assertEqual(list(Article.objects.get().clients.all()), [self.pro])

    def test_repasser_a_tous_les_clients_vide_la_liste(self):
        self.poster(visibilite="certains", clients=[self.pro.pk])
        a = Article.objects.get()
        self.client.post(f"/support/aide/{a.pk}/", {"titre": a.titre, "format": "texte", "contenu": a.contenu,
                                                     "statut": "publie", "visibilite": "clients",
                                                     "clients": [self.pro.pk]})
        self.assertFalse(a.clients.exists())

    def test_apercu(self):
        r = self.client.post("/support/aide/apercu/", {"contenu": "<p>Bonjour</p><script>x</script>"})
        donnees = r.json()
        self.assertIn("article-logos", donnees.pop("entete"))
        self.assertEqual(donnees, {"html": "<p>Bonjour</p>", "source": "<p>Bonjour</p>", "nettoye": True,
                                   "images_rangees": False,
                                   "images_perdues": ""})
        self.assertEqual(self.client.get("/support/aide/apercu/").status_code, 405)

    def test_formulaire_s_affiche(self):
        self.poster()
        a = Article.objects.get()
        r = self.client.get(f"/support/aide/{a.pk}/")
        self.assertContains(r, 'value="html"')
        self.assertContains(r, f"/support/aide/{a.pk}/export/pdf/")
        self.assertContains(r, "data-kb-coller")

    def test_reserve_a_l_equipe(self):
        self.client.logout()
        for url in ("/support/aide/apercu/", "/support/aide/export/zip/"):
            self.assertEqual(self.client.get(url).status_code, 302)


class ExportTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)
        rubrique = CategorieArticle.objects.create(nom="Messagerie")
        self.texte = Article.objects.create(titre="Configurer Outlook", rubrique=rubrique, contenu="Ouvrez Outlook.\n\nPuis Comptes.",
                                            resume="En 3 minutes", statut="publie", mots_cles="outlook")
        self.html = Article.objects.create(titre="Mot de passe", format="html", statut="brouillon",
                                           visibilite="certains", contenu=nettoyer(PAGE_IA))
        self.html.clients.add(self.pro)

    def test_markdown_d_un_article(self):
        md = export_aide.markdown_article(self.texte)
        self.assertTrue(md.startswith('---\ntitre: "Configurer Outlook"\nrubrique: "Messagerie"'))
        self.assertIn("# Configurer Outlook\n\n> En 3 minutes\n\nOuvrez Outlook.\n\nPuis Comptes.\n", md)
        md = export_aide.markdown_article(self.html)
        self.assertIn('clients: "Menuiserie Duval"', md)
        self.assertIn("## Réinitialiser son mot de passe", md)

    def test_telechargements(self):
        r = self.client.get(f"/support/aide/{self.texte.pk}/export/pdf/")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn("configurer-outlook.pdf", r["Content-Disposition"])
        r = self.client.get(f"/support/aide/{self.html.pk}/export/md/")
        self.assertIn("text/markdown", r["Content-Type"])
        self.assertIn("mot-de-passe.md", r["Content-Disposition"])
        self.assertEqual(self.client.get(f"/support/aide/{self.html.pk}/export/docx/").status_code, 404)

    def test_toute_la_base(self):
        r = self.client.get("/support/aide/export/zip/")
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(sorted(z.namelist()), ["messagerie/configurer-outlook.md", "sans-rubrique/mot-de-passe.md"])
        r = self.client.get("/support/aide/export/pdf/?q=outlook")
        self.assertTrue(r.content.startswith(b"%PDF"))
        r = self.client.get("/support/aide/export/pdf/?q=introuvable")
        self.assertRedirects(r, "/support/aide/", fetch_redirect_response=False)

    def test_le_pdf_ne_charge_rien_sur_le_reseau(self):
        lecteur = export_aide.lecteur_pdf()
        for url in ("https://images.exemple/capture.png", "http://192.0.2.10:8000/", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                lecteur.fetch(url)
        police = (export_aide.STATIQUE / "polices" / "pdf" / "inter-400.ttf").as_uri()
        self.assertTrue(lecteur.fetch(police))

    def test_texte_brut_pour_une_reponse(self):
        self.assertEqual(self.texte.texte_brut(), "Ouvrez Outlook.\n\nPuis Comptes.")
        self.assertIn("- Étape 1\n- Étape 2", self.html.texte_brut())
