"""Images de la base de connaissances : reprises d'une page importée, ajoutées à la main, servies selon les droits."""
import base64
import io
import zipfile
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from clients.models import Client
from support import export_aide, images_article
from support.contenu_html import nettoyer, preparer
from support.models import Article, ImageArticle, InvitationPortail
from support.oidc import relier_contact

from .outils import donnees

HOTE = {"HTTP_HOST": "support.exemple.fr"}


def fichier(format_="PNG", taille=(40, 20), **options):
    sortie = io.BytesIO()
    Image.new("RGB", taille, "#0B3D91").save(sortie, format_, **options)
    return sortie.getvalue()


def data(octets, type_mime="image/png"):
    return f"data:{type_mime};base64,{base64.b64encode(octets).decode()}"


PAGE = (f'<html><head><style>figure img {{ max-width: 100% }}</style></head><body><ol><li>Ouvrir le fichier'
        f'<figure><img src="{data(fichier())}" alt="Étape 1"><figcaption>Étape 1</figcaption></figure></li></ol>'
        f'</body></html>')


class NettoyageImagesTests(TestCase):
    def test_image_de_la_page_sortie_du_html(self):
        propre, images, perdues = preparer(PAGE)
        self.assertEqual((len(images), perdues), (1, 0))
        self.assertNotIn("data:", propre)
        self.assertIn(f'<img src="{images[0].adresse}" alt="Étape 1" style="max-width:100%"', propre.replace(": ", ":"))
        self.assertEqual((images[0].largeur, images[0].type_mime), (40, "image/png"))
        self.assertEqual(nettoyer(propre), propre)  # l'adresse survit au nettoyage refait à l'affichage

    def test_meme_image_deux_fois(self):
        src = data(fichier())
        propre, images, _ = preparer(f'<p><img src="{src}"><img src="{src}"></p>')
        self.assertEqual((len(images), propre.count(images[0].adresse)), (1, 2))

    def test_data_reserve_aux_images(self):
        propre = nettoyer('<p><a href="data:text/html;base64,PHNjcmlwdD4=">a</a><a href="da\nta:text/html,x">b</a>'
                          '<img src="data:image/svg+xml;base64,PHN2Zz4="><img src="data:text/html,x"></p>')
        self.assertNotIn("ta:", propre)
        self.assertNotIn("<img", propre)

    def test_images_perdues_comptees(self):
        faux = data(b"pas une image")
        propre, images, perdues = preparer(
            f'<!-- <img src="x.png"> --><p>Texte<img src="images/x.png"><img src="file:///C:/x.png">'
            f'<img src="{faux}"><img src="/deconnexion/"><img src="https://site.exemple/a b.png"></p>')
        self.assertEqual((images, perdues), ([], 4))
        self.assertEqual(propre.count("<img"), 1)
        self.assertIn("https://site.exemple/a b.png", propre)

    def test_grande_photo_reduite_sans_position_gps(self):
        exif = Image.Exif()
        exif[0x010F] = "Marque"
        image = images_article.preparer(fichier("JPEG", (3000, 1500), exif=exif))
        self.assertEqual((image.largeur, image.hauteur), (2400, 1200))
        self.assertFalse(Image.open(io.BytesIO(image.contenu)).getexif())

    def test_png_exif_retire(self):
        exif = Image.Exif()
        exif[0x010F] = "Marque"
        image = images_article.preparer(fichier("PNG", exif=exif))
        self.assertFalse(Image.open(io.BytesIO(image.contenu)).getexif())

    def test_gif_anime_garde(self):
        sortie = io.BytesIO()
        vues = [Image.new("RGB", (10, 10), c) for c in ("red", "blue")]
        vues[0].save(sortie, "GIF", save_all=True, append_images=vues[1:])
        self.assertEqual(images_article.preparer(sortie.getvalue()).contenu, sortie.getvalue())

    def test_trop_lourde_ou_illisible(self):
        with mock.patch.object(images_article, "POIDS_MAX", 10), self.assertRaises(images_article.ImageRefusee):
            images_article.preparer(fichier())
        with mock.patch.object(images_article, "PIXELS_MAX", 10), self.assertRaises(images_article.ImageRefusee):
            images_article.preparer(fichier())
        for faux in (b"", b"<svg/>", fichier("BMP")):
            with self.assertRaises(images_article.ImageRefusee):
                images_article.preparer(faux)


@override_settings(ALLOWED_HOSTS=["app.exemple.fr", "support.exemple.fr", "testserver"])
class ImagesArticleTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)

    def saisir(self, contenu, **autres):
        return {"titre": "Guide", "format": "html", "contenu": contenu, "statut": "publie", "visibilite": "clients",
                **autres}

    def test_enregistrer_une_page_avec_ses_images(self):
        r = self.client.post("/support/aide/nouveau/", self.saisir(PAGE), follow=True)
        self.assertNotContains(r, "pas pu être reprise")
        self.assertNotContains(r, "éléments non autorisés")  # la feuille de style est reprise, pas retirée
        a = Article.objects.get()
        image = a.images.get()
        self.assertIn(image.adresse, a.contenu)
        r = self.client.get(image.adresse)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
        self.assertIn("sandbox", r["Content-Security-Policy"])
        self.assertTrue(r.content.startswith(b"\x89PNG"))

    def test_formulaire_refuse_n_enregistre_rien(self):
        r = self.client.post("/support/aide/nouveau/", self.saisir(PAGE, titre=""))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(ImageArticle.objects.exists())

    def test_image_perdue_signalee(self):
        r = self.client.post("/support/aide/nouveau/", self.saisir('<p>Texte<img src="images/x.png"></p>'), follow=True)
        self.assertContains(r, "1 image n&#x27;a pas pu être reprise")

    def test_apercu_range_les_images(self):
        d = self.client.post("/support/aide/apercu/", {"contenu": PAGE}).json()
        self.assertTrue(d["images_rangees"])
        self.assertEqual(d["images_perdues"], "")
        self.assertIn(ImageArticle.objects.get().adresse, d["html"])
        d = self.client.post("/support/aide/apercu/", {"contenu": d["html"]}).json()
        self.assertFalse(d["images_rangees"])

    def test_envoyer_une_image(self):
        r = self.client.post("/support/aide/images/", {"image": SimpleUploadedFile("a.jpg", fichier("JPEG"))})
        self.assertEqual(r.json()["adresse"], ImageArticle.objects.get().adresse)
        r = self.client.post("/support/aide/images/", {"image": SimpleUploadedFile("a.png", b"<svg/>")})
        self.assertEqual(r.status_code, 400)
        self.assertIn("PNG", r.json()["erreur"])
        self.assertEqual(self.client.post("/support/aide/images/").status_code, 400)

    def test_enregistre_hors_formulaire(self):
        a = Article.objects.create(titre="Import", format="html", contenu=PAGE)
        self.assertNotIn("data:", a.contenu)
        self.assertEqual(a.images.count(), 1)

    def test_images_inutilisees_effacees(self):
        a = Article.objects.create(titre="Guide", format="html", contenu=PAGE)
        recente = images_article.preparer(fichier())
        recente.save()
        ImageArticle.objects.exclude(pk=recente.pk).update(cree_le=timezone.now() - timedelta(days=8))
        a.save()
        self.assertEqual(ImageArticle.objects.count(), 2)  # l'une est citée, l'autre vient d'être envoyée
        a.contenu = "<p>Sans image</p>"
        a.save()
        self.assertEqual(ImageArticle.objects.get(), recente)

    def test_portail_suit_les_droits_de_l_article(self):
        rival = Client.objects.create(nom="Boulangerie Rival", statut="client")
        articles = {}
        for cle, champs, client in (("tous", {}, None), ("duval", {"visibilite": "certains"}, self.pro),
                                    ("rival", {"visibilite": "certains"}, rival), ("interne", {"visibilite": "interne"}, None),
                                    ("brouillon", {"statut": "brouillon"}, None)):
            a = Article.objects.create(titre=cle, format="html", contenu=PAGE, **{"statut": "publie", **champs})
            if client:
                a.clients.add(client)
            articles[cle] = a.images.get().adresse
        orpheline = images_article.preparer(fichier())
        orpheline.save()
        articles["orpheline"] = orpheline.adresse

        self.client.logout()
        self.assertNotEqual(self.client.get(articles["tous"], **HOTE).status_code, 200)
        u = User.objects.create_user("ak-1", email="sophie@duval.fr")
        InvitationPortail.objects.create(contact=self.sophie, envoyee_le=timezone.now())
        self.client.force_login(u)
        relier_contact(u)
        self.assertContains(self.client.get("/aide/tous/", **HOTE), articles["tous"])
        statuts = {cle: self.client.get(adresse, **HOTE).status_code for cle, adresse in articles.items()}
        self.assertEqual(statuts, {"tous": 200, "duval": 200, "rival": 404, "interne": 404, "brouillon": 404,
                                   "orpheline": 404})

    def test_exports(self):
        a = Article.objects.create(titre="Guide", format="html", contenu=PAGE)
        image = a.images.get()
        html = images_article.integrer(a.contenu_html())
        self.assertIn('src="data:image/png;base64,', html)
        import pypdf
        pdf = pypdf.PdfReader(io.BytesIO(export_aide.pdf_articles([a])))
        self.assertEqual(sum(len(p.images) for p in pdf.pages), 1)

        r = self.client.get(f"/support/aide/{a.pk}/export/md/")
        self.assertEqual(r["Content-Type"], "application/zip")
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            self.assertEqual(set(z.namelist()), {"guide.md", f"images/{image.nom_fichier}"})
            self.assertIn(f"![Étape 1](images/{image.nom_fichier})", z.read("guide.md").decode())
        with zipfile.ZipFile(io.BytesIO(export_aide.zip_markdown([a]))) as z:
            self.assertIn(f"images/{image.nom_fichier}", z.namelist())
            self.assertIn(f"(../images/{image.nom_fichier})", z.read("sans-rubrique/guide.md").decode())
