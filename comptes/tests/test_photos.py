"""Photos de profil : envoi, réencodage, reprise du fournisseur d'identité, accès réservé à l'équipe."""
import base64
import io
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from comptes import photos
from comptes.models import Profil
from comptes.oidc import AuthentikBackend

User = get_user_model()


def image(format_="PNG", taille=(400, 300), couleur=(200, 30, 30)):
    sortie = io.BytesIO()
    Image.new("RGB", taille, couleur).save(sortie, format_)
    return sortie.getvalue()


class NormaliserTests(TestCase):
    def test_carre_webp(self):
        octets, type_mime = photos.normaliser(image("JPEG", (1200, 800)))
        self.assertEqual(type_mime, "image/webp")
        with Image.open(io.BytesIO(octets)) as im:
            self.assertEqual((im.format, im.size), ("WEBP", (photos.COTE, photos.COTE)))

    def test_refus(self):
        for mauvais in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"pas une image"):
            with self.assertRaises(photos.PhotoRefusee):
                photos.normaliser(mauvais)

    def test_svg_d_initiales_ignore(self):
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode()
        self.assertIsNone(photos.lire(svg))
        png = "data:image/png;base64," + base64.b64encode(image()).decode()
        self.assertEqual(photos.lire(png)[:4], b"\x89PNG")

    def test_http_refuse(self):
        self.assertIsNone(photos.lire("http://exemple.fr/a.png"))


class ProfilTests(TestCase):
    def setUp(self):
        cache.clear()
        self.u = User.objects.create_user("camille", "camille@exemple.fr", "x", is_staff=True, first_name="Camille")
        self.client.force_login(self.u)

    def test_envoi_affichage_et_retrait(self):
        r = self.client.get("/preferences/profil/")
        self.assertContains(r, "Choisir une photo")
        fichier = SimpleUploadedFile("moi.jpg", image("JPEG"), content_type="image/jpeg")
        self.client.post("/preferences/profil/photo/", {"photo": fichier})
        p = Profil.objects.get(utilisateur=self.u)
        self.assertEqual((p.photo_source, p.suivre_idp), ("perso", False))
        r = self.client.get("/")
        self.assertContains(r, f'src="/preferences/photo/{self.u.pk}/?v=')
        r = self.client.get(f"/preferences/photo/{self.u.pk}/?v=1")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/webp"))
        self.assertIn("private", r["Cache-Control"])
        self.client.post("/preferences/profil/photo/", {"action": "retirer"})
        self.assertEqual(self.client.get(f"/preferences/photo/{self.u.pk}/").status_code, 404)
        self.assertNotContains(self.client.get("/"), "/preferences/photo/")

    def test_fichier_refuse(self):
        fichier = SimpleUploadedFile("x.svg", b"<svg/>", content_type="image/svg+xml")
        r = self.client.post("/preferences/profil/photo/", {"photo": fichier}, follow=True)
        self.assertContains(r, "Image illisible")
        self.assertFalse(Profil.objects.filter(utilisateur=self.u, photo__isnull=False).exists())

    def test_photo_reservee_a_l_equipe(self):
        photos.enregistrer_perso(self.u, image())
        self.client.logout()
        self.assertNotEqual(self.client.get(f"/preferences/photo/{self.u.pk}/").status_code, 200)

    def test_nom_modifiable_pour_un_compte_local(self):
        self.client.post("/preferences/profil/", {"action": "nom", "first_name": "Cam", "last_name": "Martin"})
        self.u.refresh_from_db()
        self.assertEqual(self.u.get_full_name(), "Cam Martin")


@override_settings(OIDC_RP_CLIENT_ID="x", OIDC_RP_CLIENT_SECRET="y", OIDC_OP_TOKEN_ENDPOINT="https://idp/t",
                   OIDC_OP_USER_ENDPOINT="https://idp/u", OIDC_OP_JWKS_ENDPOINT="https://idp/j")
class FournisseurTests(TestCase):
    def setUp(self):
        cache.clear()
        self.b = AuthentikBackend()

    def claims(self, photo):
        c = {"sub": "abc", "email": "camille@exemple.fr", "name": "Camille Martin", "groups": ["PSA - utilisateurs"]}
        if photo is not None:
            c["picture"] = photo
        return c

    def test_photo_reprise_a_la_connexion(self):
        png = "data:image/png;base64," + base64.b64encode(image()).decode()
        u = self.b.create_user(self.claims(png))
        p = Profil.objects.get(utilisateur=u)
        self.assertEqual(p.photo_source, "idp")
        self.assertTrue(p.photo)
        # Même photo : pas relue ; initiales SVG chez le fournisseur : la photo reprise disparaît.
        with mock.patch("comptes.photos.lire") as lire:
            self.b.update_user(u, self.claims(png))
            lire.assert_not_called()
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg/>").decode()
        self.b.update_user(u, self.claims(svg))
        p.refresh_from_db()
        self.assertIsNone(p.photo)

    def test_photo_choisie_jamais_ecrasee(self):
        u = self.b.create_user(self.claims(None))
        photos.enregistrer_perso(u, image(couleur=(0, 0, 255)))
        avant = bytes(Profil.objects.get(utilisateur=u).photo)
        png = "data:image/png;base64," + base64.b64encode(image()).decode()
        self.b.update_user(u, self.claims(png))
        self.assertEqual(bytes(Profil.objects.get(utilisateur=u).photo), avant)

    def test_photo_illisible_n_empeche_pas_la_connexion(self):
        with mock.patch("comptes.photos._telecharger", side_effect=RuntimeError("panne")):
            u = self.b.create_user(self.claims("https://idp.exemple.fr/media/a.png"))
        self.assertTrue(u.pk)

    def test_compte_desactive_perd_sa_session(self):
        u = self.b.create_user(self.claims(None))
        self.assertEqual(self.b.get_user(u.pk), u)
        u.is_active = False
        u.save()
        self.assertIsNone(self.b.get_user(u.pk))

    @override_settings(SUPPORT_AUTHENTIK_API="https://idp.exemple.fr/api/v3", SUPPORT_AUTHENTIK_JETON="j")
    def test_synchronisation_reprend_les_avatars(self):
        from droits.synchro import synchroniser
        u = self.b.create_user(self.claims(None))
        png = "data:image/png;base64," + base64.b64encode(image()).decode()

        def appel(methode, chemin, corps=None, **p):
            if chemin == "/core/groups/":
                return {"results": [], "pagination": {"next": 0}}
            return {"results": [{"uid": "abc", "email": "camille@exemple.fr", "avatar": png}],
                    "pagination": {"next": 0}}
        with mock.patch("support.authentik._appel", side_effect=appel):
            resume = synchroniser()
        self.assertIn("1 photo de profil mise à jour", resume)
        self.assertEqual(Profil.objects.get(utilisateur=u).photo_source, "idp")
