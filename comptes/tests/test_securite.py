"""Outils de config/securite.py : adresse IP du visiteur, fichiers servis, adresse de retour."""
import io
import ipaddress

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from config.securite import adresse_interne, adresse_ip, servir_fichier

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


class AdresseIpTests(SimpleTestCase):
    def ip(self, transmise=None, directe="172.18.0.5"):
        en_tetes = {"HTTP_X_FORWARDED_FOR": transmise} if transmise is not None else {}
        return adresse_ip(RequestFactory().get("/", REMOTE_ADDR=directe, **en_tetes))

    def test_sans_relais(self):
        self.assertEqual(self.ip(directe="203.0.113.7"), "203.0.113.7")

    def test_derriere_un_relais_prive(self):
        self.assertEqual(self.ip("203.0.113.7"), "203.0.113.7")
        self.assertEqual(self.ip("203.0.113.7, 10.8.0.1, 192.168.1.20"), "203.0.113.7")

    def test_une_adresse_inventee_par_le_visiteur_est_ignoree(self):
        # Le visiteur écrit « 1.2.3.4 » dans sa requête ; le relais ajoute la vraie adresse à droite.
        self.assertEqual(self.ip("1.2.3.4, 203.0.113.7"), "203.0.113.7")
        self.assertEqual(self.ip("n'importe quoi, 203.0.113.7, 10.0.0.2"), "203.0.113.7")

    def test_un_en_tete_envoye_sans_relais_ne_trompe_pas(self):
        self.assertEqual(self.ip("1.2.3.4", directe="203.0.113.7"), "203.0.113.7")

    @override_settings(PSA_PROXYS_CONFIANCE=(ipaddress.ip_network("198.51.100.0/24"),))
    def test_relais_public_declare(self):
        self.assertEqual(self.ip("203.0.113.7, 198.51.100.9"), "203.0.113.7")

    def test_reseau_local_et_formes_particulieres(self):
        self.assertEqual(self.ip("192.168.1.50, 10.0.0.2"), "192.168.1.50")
        self.assertEqual(self.ip("[2001:db8::1]:443"), "2001:db8::1")
        self.assertEqual(self.ip("203.0.113.7:51234"), "203.0.113.7")
        self.assertIsNone(self.ip(directe=""))


class FichiersServisTests(SimpleTestCase):
    def test_une_image_s_affiche(self):
        r = servir_fichier(io.BytesIO(PNG), "photo.png", "image/png")
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertTrue(r["Content-Disposition"].startswith("inline"))
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")

    def test_un_svg_annonce_comme_image_se_telecharge(self):
        for annonce in ("image/svg+xml", "image/png", "text/html", ""):
            r = servir_fichier(io.BytesIO(SVG), "logo.png", annonce)
            self.assertTrue(r["Content-Disposition"].startswith("attachment"), annonce)
            self.assertEqual(r["Content-Type"], "application/octet-stream", annonce)
            self.assertIn("sandbox", r["Content-Security-Policy"])

    def test_un_pdf_s_affiche_et_un_faux_pdf_se_telecharge(self):
        r = servir_fichier(io.BytesIO(b"%PDF-1.7\n..."), "devis.pdf", "application/octet-stream")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r["Content-Disposition"].startswith("inline"))
        r = servir_fichier(io.BytesIO(b"<html><script>alert(1)</script>"), "devis.pdf", "text/html")
        self.assertTrue(r["Content-Disposition"].startswith("attachment"))
        self.assertEqual(r["Content-Type"], "application/octet-stream")

    def test_un_document_garde_son_type(self):
        r = servir_fichier(io.BytesIO(b"PK\x03\x04"), "plan.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.assertTrue(r["Content-Type"].startswith("application/vnd.openxmlformats"))
        self.assertTrue(r["Content-Disposition"].startswith("attachment"))


class AdresseInterneTests(SimpleTestCase):
    def test_retour(self):
        requete = RequestFactory().get("/")
        self.assertEqual(adresse_interne(requete, "/clients/3/?onglet=contacts", "/"), "/clients/3/?onglet=contacts")
        for mauvaise in ("//ailleurs.test", "/\\ailleurs.test", "https://ailleurs.test/", "javascript:alert(1)", "", None,
                         "/\t/ailleurs.test"):
            self.assertEqual(adresse_interne(requete, mauvaise, "/defaut/"), "/defaut/", mauvaise)


class CachePartageTests(TestCase):
    def test_le_cache_est_dans_la_base(self):
        """Compteurs de limitation communs à tous les processus (gunicorn, tâches planifiées)."""
        from django.conf import settings
        self.assertIn("DatabaseCache", settings.CACHES["default"]["BACKEND"])
        cache.add("essai-compteur", 0, 60)
        self.assertEqual(cache.incr("essai-compteur"), 1)
        self.assertEqual(cache.incr("essai-compteur"), 2)
