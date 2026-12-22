import os
from io import StringIO
from unittest import mock

from cryptography.fernet import Fernet
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from clients.models import Client
from integrations import chiffrement, registre, secrets
from integrations.base import ErreurConfiguration
from integrations.models import Integration, JournalSynchro, SecretConnecteur
from integrations.tests.outils import ConnecteurFactice
from integrations_unifi.models import CleUniFi

VARIABLE = "INTEGRATION_FACTICE_JETON"
FICHE = "/reglages/integrations/factice/"
SAISIE = FICHE + "secrets/"
EFFACER = SAISIE + "jeton/effacer/"


def ancien_jeton(valeur, secret_key):
    """Valeur écrite par la 2.6.0 et avant (Fernet)."""
    f = chiffrement._fernet(secret_key)
    assert isinstance(f, Fernet)
    return f.encrypt(valeur.encode()).decode()


class ChiffrementTests(SimpleTestCase):
    def test_aller_retour_aes_256(self):
        a, b = chiffrement.chiffrer("clé-é"), chiffrement.chiffrer("clé-é")
        self.assertTrue(a.startswith("v2:"))
        self.assertNotEqual(a, b)
        self.assertEqual(chiffrement.dechiffrer(a), "clé-é")
        with mock.patch.object(chiffrement, "AESGCM") as aes:
            chiffrement._aes("x")
        self.assertEqual(len(aes.call_args[0][0]), 32)  # 256 bits

    def test_contexte_different_ou_valeur_alteree(self):
        a = chiffrement.chiffrer("secret", "datto/cle/")
        self.assertEqual(chiffrement.dechiffrer(a, "datto/cle/"), "secret")
        self.assertEqual(chiffrement.dechiffrer(a, "datto/secret/"), "")
        self.assertEqual(chiffrement.dechiffrer(a[:-6] + "AAAAA="), "")
        for casse in ("v2:", "v2:abc", "v2:é", "", "n'importe quoi"):
            self.assertEqual(chiffrement.dechiffrer(casse), "", casse)

    def test_changement_de_secret_key(self):
        with self.settings(SECRET_KEY="ancienne", SECRET_KEY_FALLBACKS=[]):
            v2, v1 = chiffrement.chiffrer("s"), ancien_jeton("s", "ancienne")
        with self.settings(SECRET_KEY="nouvelle", SECRET_KEY_FALLBACKS=[]):
            self.assertEqual((chiffrement.dechiffrer(v2), chiffrement.dechiffrer(v1)), ("", ""))
        with self.settings(SECRET_KEY="nouvelle", SECRET_KEY_FALLBACKS=["ancienne"]):
            self.assertEqual((chiffrement.dechiffrer(v2), chiffrement.dechiffrer(v1)), ("s", "s"))


class Base(TestCase):
    def setUp(self):
        ConnecteurFactice.panne = False
        self.admin = User.objects.create_superuser("camille", password="x")
        self.client.force_login(self.admin)
        self.integration = Integration.objects.create(code="factice", reglages={"url_api": "https://api.exemple.fr"})
        self.c = ConnecteurFactice(self.integration)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(VARIABLE, None)


class LectureTests(Base):
    def test_l_ecran_passe_avant_le_serveur(self):
        s = self.c.secrets[0]
        with self.assertRaisesRegex(ErreurConfiguration, "à coller dans"):
            self.c.secret("jeton")
        os.environ[VARIABLE] = "du-serveur"
        self.assertEqual(self.c.secret("jeton"), "du-serveur")
        secrets.enregistrer(self.c, s, "de-l-ecran", par=self.admin)
        self.assertEqual(self.c.secret("jeton"), "de-l-ecran")
        self.assertTrue(secrets.effacer(self.c, s))
        self.assertFalse(secrets.effacer(self.c, s))
        self.assertEqual(self.c.secret("jeton"), "du-serveur")

    def test_illisible_ne_revient_pas_au_serveur(self):
        os.environ[VARIABLE] = "du-serveur"
        secrets.enregistrer(self.c, self.c.secrets[0], "de-l-ecran")
        with self.settings(SECRET_KEY="autre", SECRET_KEY_FALLBACKS=[]):
            with self.assertRaisesRegex(ErreurConfiguration, "ne se déchiffre plus"):
                self.c.secret("jeton")
            self.assertEqual(self.c.manquants(), ["Jeton d'API"])
            self.client.force_login(self.admin)  # la session est signée par SECRET_KEY
            self.assertContains(self.client.get(FICHE), "Illisible")

    def test_un_secret_par_client(self):
        s = self.c.secrets[0]
        a, b = (Client.objects.create(nom=n, statut="client") for n in ("Duval", "Morel"))
        secrets.enregistrer(self.c, s, "societe")
        secrets.enregistrer(self.c, s, "cle-a", client=a)
        self.assertEqual(secrets.lire(self.c, "jeton"), "societe")
        self.assertEqual(secrets.lire(self.c, "jeton", client=a), "cle-a")
        self.assertIsNone(secrets.lire(self.c, "jeton", client=b))
        with self.assertRaises(IntegrityError), transaction.atomic():
            SecretConnecteur.objects.create(connecteur="factice", code="jeton", chiffree="x", defini_le="2026-12-22T10:00Z")
        ligne = SecretConnecteur.objects.get(client=a)
        SecretConnecteur.objects.filter(client=None).update(chiffree=ligne.chiffree)  # recopiée ailleurs : illisible
        self.assertEqual(secrets.lire(self.c, "jeton"), "")

    def test_jeton_d_acces_en_cache_oublie(self):
        from integrations_pax8.connecteur import CLE_CACHE
        c = registre.connecteur("pax8")
        cache.set(CLE_CACHE, "ancien", 60)
        secrets.enregistrer(c, c.secrets[0], "nouveau")
        self.assertIsNone(cache.get(CLE_CACHE))
        ingram = registre.connecteur("ingram")
        for s in ingram.secrets:  # premier secret : rien à oublier, et pas d'erreur
            secrets.enregistrer(ingram, s, "v")
        cache.set(ingram.api._cle_cache(), "ancien", 60)
        secrets.enregistrer(ingram, ingram.secrets[1], "w")
        self.assertIsNone(cache.get(ingram.api._cle_cache()))


class EcranTests(Base):
    def test_coller_enregistre_teste_et_ne_reaffiche_jamais(self):
        r = self.client.get(FICHE)
        self.assertContains(r, 'type="password"')
        self.assertContains(r, "Absente")
        r = self.client.post(SAISIE, {"secret_jeton": "  valeur-tres-secrete\n"}, follow=True)
        self.assertRedirects(r, FICHE)
        self.assertContains(r, "Enregistré et chiffré")
        self.assertContains(r, "Connecté à https://api.exemple.fr.")
        self.assertContains(r, "Définie le")
        self.assertNotContains(r, "valeur-tres-secrete")
        self.assertEqual(self.c.secret("jeton"), "valeur-tres-secrete")
        ligne = SecretConnecteur.objects.get()
        self.assertEqual(ligne.defini_par, self.admin)
        self.assertNotIn("valeur-tres-secrete", ligne.chiffree)
        self.client.post(SAISIE, {"secret_jeton": "seconde"})
        self.assertEqual(self.c.secret("jeton"), "seconde")
        self.assertEqual(SecretConnecteur.objects.count(), 1)
        journal = JournalSynchro.objects.filter(action="secret")
        self.assertEqual([j.message for j in journal.order_by("pk")], ["Valeur définie à l'écran.", "Valeur remplacée à l'écran."])
        self.assertEqual({j.par for j in journal}, {self.admin})
        for j in JournalSynchro.objects.all():
            self.assertNotIn("secrete", f"{j.message}{j.details}{j.libelle}")

    def test_case_vide_ne_change_rien(self):
        secrets.enregistrer(self.c, self.c.secrets[0], "gardee")
        r = self.client.post(SAISIE, {"secret_jeton": "   "}, follow=True)
        self.assertContains(r, "Collez une valeur")
        self.assertEqual(self.c.secret("jeton"), "gardee")
        self.client.post(SAISIE, {"secret_jeton": "x" * (secrets.LONGUEUR_MAX + 1)})
        self.assertEqual(self.c.secret("jeton"), "gardee")

    def test_echec_du_test_garde_la_cle(self):
        ConnecteurFactice.panne = True
        r = self.client.post(SAISIE, {"secret_jeton": "k"}, follow=True)
        self.assertContains(r, "Le test de connexion a échoué : Serveur injoignable.")
        self.assertEqual(self.c.secret("jeton"), "k")

    def test_effacer(self):
        secrets.enregistrer(self.c, self.c.secrets[0], "k")
        self.assertEqual(self.client.get(EFFACER).status_code, 405)
        r = self.client.post(EFFACER, follow=True)
        self.assertContains(r, "valeur effacée")
        self.assertFalse(SecretConnecteur.objects.exists())
        self.assertEqual(self.client.post(SAISIE + "inconnu/effacer/").status_code, 404)

    def test_reserve_aux_administrateurs(self):
        secrets.enregistrer(self.c, self.c.secrets[0], "k")
        self.client.force_login(User.objects.create_user("jp", password="x", is_staff=True))
        self.assertEqual(self.client.post(SAISIE, {"secret_jeton": "pirate"}).status_code, 403)
        self.assertEqual(self.client.post(EFFACER).status_code, 403)
        self.assertEqual(self.c.secret("jeton"), "k")

    def test_unifi_garde_son_propre_ecran(self):
        r = self.client.get("/reglages/integrations/unifi/")
        self.assertNotContains(r, "secret_cle\"")
        self.assertContains(r, "INTEGRATION_UNIFI_CLE")
        self.assertEqual(self.client.post("/reglages/integrations/unifi/secrets/cle/effacer/").status_code, 404)

    def test_chaque_fiche_s_affiche(self):
        for cls in registre.classes():
            with self.subTest(cls.code):
                self.assertEqual(self.client.get(f"/reglages/integrations/{cls.code}/").status_code, 200)


class RechiffrerTests(Base):
    def test_ancien_format_et_changement_de_cle(self):
        with self.settings(SECRET_KEY="ancienne", SECRET_KEY_FALLBACKS=[]):
            CleUniFi.objects.create(libelle="A", chiffree=ancien_jeton("unifi", "ancienne"))
            secrets.enregistrer(self.c, self.c.secrets[0], "factice")
        with self.settings(SECRET_KEY="nouvelle", SECRET_KEY_FALLBACKS=["ancienne"]):
            sortie = StringIO()
            call_command("rechiffrer_secrets", stdout=sortie)
            self.assertIn("2 secret(s) réécrit(s)", sortie.getvalue())
        with self.settings(SECRET_KEY="nouvelle", SECRET_KEY_FALLBACKS=[]):
            self.assertEqual(CleUniFi.objects.get().valeur, "unifi")
            self.assertTrue(CleUniFi.objects.get().chiffree.startswith("v2:"))
            self.assertEqual(self.c.secret("jeton"), "factice")
        with self.settings(SECRET_KEY="perdue", SECRET_KEY_FALLBACKS=[]):
            avant = CleUniFi.objects.get().chiffree
            with self.assertRaisesRegex(CommandError, "Illisibles"):
                call_command("rechiffrer_secrets", stdout=StringIO())
            self.assertEqual(CleUniFi.objects.get().chiffree, avant)
