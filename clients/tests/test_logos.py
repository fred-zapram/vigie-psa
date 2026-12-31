"""Logo du client : affichage à la place des initiales, et dépôt du fichier dans le dossier du client."""
import io
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from PIL import Image

from clients.models import Client, LogoClient
from fichiers.kdrive import KDriveStorage


def image(format_="PNG", taille=(1200, 400)):
    sortie = io.BytesIO()
    Image.new("RGB", taille, "#0B3D91").save(sortie, format_)
    return sortie.getvalue()


class LogoTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("camille"))
        self.c = Client.objects.create(nom="Menuiserie Duval", statut="client", categorie="pme", dossier_a_creer=False)
        Client.objects.create(nom="Ferme Martin", statut="client")

    def envoyer(self, octets, nom="logo.png", **champs):
        r = self.client.post(f"/clients/{self.c.pk}/modifier/", {
            "categorie": "pme", "statut": self.c.statut, "nom": self.c.nom, "code": self.c.code,
            "logo": SimpleUploadedFile(nom, octets), **champs})
        self.assertEqual(r.status_code, 302)
        return LogoClient.objects.get(client=self.c)

    def deposer(self):
        ecrits, effaces = {}, []
        with (mock.patch.object(KDriveStorage, "preparer_dossier"),
              mock.patch.object(KDriveStorage, "remplacer", side_effect=lambda n, f: ecrits.update({n: f.read()})),
              mock.patch.object(KDriveStorage, "delete", side_effect=effaces.append)):
            call_command("clients_dossiers", stdout=io.StringIO())
        return ecrits, effaces

    # --- Affichage -----------------------------------------------------------------------------------

    def test_logo_a_la_place_des_initiales(self):
        logo = self.envoyer(image())
        self.assertLessEqual(Image.open(io.BytesIO(logo.contenu)).width, 600)
        for page in ("/clients/", f"/clients/{self.c.pk}/", "/recherche/?q=menuiserie"):
            with self.subTest(page=page):
                r = self.client.get(page)
                self.assertContains(r, logo.adresse)
                self.assertNotContains(r, ">MD</span>")
        self.assertContains(self.client.get("/clients/"), ">FM</span>")
        r = self.client.get(logo.adresse)
        self.assertEqual((r.status_code, r["Content-Type"], r.content), (200, "image/png", bytes(logo.contenu)))

    def test_logo_absent_ou_visiteur_non_connecte(self):
        self.assertEqual(self.client.get(f"/clients/{self.c.pk}/logo/").status_code, 404)
        logo = self.envoyer(image())
        self.client.logout()
        self.assertEqual(self.client.get(logo.adresse).status_code, 302)

    def test_la_liste_ne_charge_pas_les_images(self):
        self.envoyer(image())
        with mock.patch.object(LogoClient, "refresh_from_db", side_effect=AssertionError("image lue")):
            self.assertEqual(self.client.get("/clients/").status_code, 200)

    # --- Dépôt dans le dossier du client ---------------------------------------------------------------

    def test_sans_serveur_de_fichiers_le_logo_attend(self):
        self.envoyer(image())
        self.assertEqual(self.deposer(), ({}, []))
        logo = LogoClient.objects.get()
        self.assertTrue(logo.a_deposer and logo.original)

    @override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                       KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="Commun")
    def test_depot_puis_remplacement(self):
        dossier = self.c.dossier_nextcloud
        original = image()
        self.envoyer(original)
        self.assertEqual(self.deposer(), ({f"{dossier}Charte graphique/Logo.png": original}, []))
        logo = LogoClient.objects.get()
        self.assertEqual((logo.a_deposer, bytes(logo.original), logo.fichier), (False, b"", f"{dossier}Charte graphique/Logo.png"))
        self.assertTrue(logo.contenu)
        self.assertEqual(self.deposer(), ({}, []))  # une seule fois
        autre = image("JPEG")
        self.envoyer(autre, "logo.jpg")
        self.assertEqual(self.deposer(), ({f"{dossier}Charte graphique/Logo.jpg": autre}, [f"{dossier}Charte graphique/Logo.png"]))

    @override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                       KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="Commun")
    def test_logo_pose_a_la_racine_par_la_2_13_0(self):
        self.envoyer(image())
        ancien = f"{self.c.dossier_nextcloud}Logo.png"
        cible = f"{self.c.dossier_nextcloud}Charte graphique/Logo.png"
        for presents, deplaces, fichier in (([ancien], [(ancien, cible)], cible), ([ancien, cible], [], cible),
                                            ([], [], "")):
            with self.subTest(presents=presents):
                LogoClient.objects.update(a_deposer=False, fichier=ancien)
                with (mock.patch.object(KDriveStorage, "exists", side_effect=lambda n: n in presents),
                      mock.patch.object(KDriveStorage, "deplacer") as deplacer):
                    self.assertEqual(self.deposer(), ({}, []))
                    self.assertEqual(self.deposer(), ({}, []))  # une seule fois
                self.assertEqual([a.args for a in deplacer.call_args_list], deplaces)
                self.assertEqual(LogoClient.objects.get().fichier, fichier)

    @override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                       KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="Commun")
    def test_prospect_et_panne(self):
        Client.objects.filter(pk=self.c.pk).update(statut="prospect", dossier_a_creer=True)
        self.c.refresh_from_db()
        self.envoyer(image())
        self.assertEqual(self.deposer(), ({}, []))
        Client.objects.filter(pk=self.c.pk).update(statut="client")
        with (mock.patch.object(KDriveStorage, "preparer_dossier"),
              mock.patch.object(KDriveStorage, "remplacer", side_effect=TimeoutError("délai"))):
            with self.assertRaisesRegex(CommandError, "kDrive : délai"):
                call_command("clients_dossiers", stdout=io.StringIO())
        self.assertTrue(LogoClient.objects.get().a_deposer)
        self.assertEqual(len(self.deposer()[0]), 1)
