"""Comptes locaux : connexion par identifiant ou mail, blocage, mot de passe oublié, lien de connexion,
double authentification (TOTP) et codes de secours."""
import base64
import re
import time

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from comptes import connexion, totp
from comptes.models import AppAuthentification, DoubleAuthentification, EvenementConnexion

MDP = "une phrase assez longue 42"


def _lien(corps):
    return re.search(r"https?://\S+", corps).group(0)


@override_settings(PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class ConnexionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "camille", "camille@exemple.fr", MDP, is_staff=True, first_name="Camille")

    def test_par_identifiant_et_par_adresse(self):
        r = self.client.post("/connexion/", {"username": "camille", "password": MDP})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.client.logout()
        r = self.client.post("/connexion/", {"username": "Camille@Exemple.fr", "password": MDP})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.assertEqual(EvenementConnexion.objects.filter(reussi=True).count(), 2)

    def test_message_unique_et_blocage(self):
        r = self.client.post("/connexion/", {"username": "inconnu", "password": "x"})
        self.assertContains(r, "Identifiant ou mot de passe incorrect.")
        for _i in range(5):
            self.client.post("/connexion/", {"username": "camille", "password": "faux"})
        r = self.client.post("/connexion/", {"username": "camille", "password": MDP})
        self.assertContains(r, "Trop d'essais")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_compte_fournisseur_et_hors_equipe_refuses(self):
        get_user_model().objects.create_user("ak-123", "ak@exemple.fr", MDP, is_staff=True)
        get_user_model().objects.create_user("client", "client@exemple.fr", MDP, is_staff=False)
        r = self.client.post("/connexion/", {"username": "client", "password": MDP})
        self.assertContains(r, "Identifiant ou mot de passe incorrect.")
        self.client.post("/connexion/mot-de-passe-oublie/", {"email": "ak@exemple.fr"})
        self.assertEqual(len(mail.outbox), 0)

    def test_pages_fermees_sans_reglage(self):
        with override_settings(PSA_CONNEXION_PAR_MAIL=False):
            self.assertEqual(self.client.get("/connexion/lien/").status_code, 404)
            self.assertEqual(self.client.get("/connexion/mot-de-passe-oublie/").status_code, 404)
            self.assertNotContains(self.client.get("/connexion/"), "Mot de passe oublié")


@override_settings(PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class MotDePasseOublieTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("camille", "camille@exemple.fr", MDP, is_staff=True)

    def test_parcours_complet(self):
        r = self.client.post("/connexion/mot-de-passe-oublie/", {"email": "camille@exemple.fr"})
        self.assertRedirects(r, "/connexion/mot-de-passe-oublie/envoye/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(mail.outbox[0].alternatives)
        lien = _lien(mail.outbox[0].body)
        r = self.client.get(lien, follow=True)
        self.assertContains(r, "Nouveau mot de passe")
        nouveau = "autre phrase bien plus longue"
        r = self.client.post(r.redirect_chain[-1][0], {"new_password1": nouveau, "new_password2": nouveau})
        self.assertRedirects(r, "/connexion/", fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(nouveau))
        self.assertEqual(len(mail.outbox), 2)  # avis « mot de passe changé »
        # Le lien ne sert qu'une fois.
        r = self.client.get(lien, follow=True)
        self.assertContains(r, "plus valable")

    def test_adresse_inconnue_meme_reponse(self):
        r = self.client.post("/connexion/mot-de-passe-oublie/", {"email": "personne@exemple.fr"})
        self.assertRedirects(r, "/connexion/mot-de-passe-oublie/envoye/")
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_par_adresse(self):
        for _i in range(5):
            self.client.post("/connexion/mot-de-passe-oublie/", {"email": "camille@exemple.fr"})
        self.assertEqual(len(mail.outbox), connexion.DEMANDES_PAR_ADRESSE)


@override_settings(PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class LienConnexionTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("camille", "camille@exemple.fr", MDP, is_staff=True)

    def _demander(self):
        self.client.post("/connexion/lien/", {"email": "camille@exemple.fr"})
        return _lien(mail.outbox[-1].body)

    def test_ouvrir_ne_connecte_pas_le_bouton_si(self):
        lien = self._demander()
        r = self.client.get(lien)
        self.assertContains(r, "camille@exemple.fr")
        self.assertNotIn("_auth_user_id", self.client.session)
        r = self.client.post(lien)
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        # Usage unique : la connexion a changé l'état du compte.
        self.client.logout()
        self.assertEqual(self.client.post(lien).status_code, 400)

    def test_expire(self):
        lien = self._demander()
        with override_settings(PSA_LIEN_CONNEXION_MINUTES=0):
            time.sleep(1)
            self.assertEqual(self.client.get(lien).status_code, 400)

    def test_jeton_trafique(self):
        self.assertEqual(self.client.get("/connexion/lien/abc:def:ghi/").status_code, 400)

    def test_suivant_hors_site_ignore(self):
        self.client.post("/connexion/lien/", {"email": "camille@exemple.fr", "next": "https://ailleurs.example/"})
        self.assertNotIn("ailleurs", mail.outbox[-1].body)


@override_settings(PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class DoubleAuthentificationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("camille", "camille@exemple.fr", MDP, is_staff=True)

    def _activer(self):
        self.client.force_login(self.user)
        r = self.client.get("/preferences/securite/")
        self.assertContains(r, "<svg")
        secret = self.client.session["comptes_mfa_secret"]
        r = self.client.post("/preferences/securite/activer/", {"code": totp.code(secret, totp.pas_courant())})
        r = self.client.get("/preferences/securite/")
        codes = re.findall(r"<code>([a-z0-9]{5}-[a-z0-9]{5})</code>", r.content.decode())
        self.assertEqual(len(codes), totp.NB_CODES_SECOURS)
        self.client.logout()
        return secret, codes

    def test_rfc6238(self):
        # Vecteur de test de la RFC 6238 (SHA-1, T = 59 s) : 94287082 → 6 derniers chiffres.
        secret = base64.b32encode(b"12345678901234567890").decode()  # graine de la RFC
        self.assertEqual(totp.code(secret, 59 // 30), "287082")

    def test_code_demande_apres_mot_de_passe(self):
        secret, _codes = self._activer()
        r = self.client.post("/connexion/", {"username": "camille", "password": MDP})
        self.assertRedirects(r, "/connexion/verification/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        r = self.client.post("/connexion/verification/", {"code": "000000"})
        self.assertContains(r, "Code incorrect")
        da = DoubleAuthentification.objects.get(utilisateur=self.user)
        bon = totp.code(secret, totp.pas_courant() + 1)  # pas suivant : jamais servi
        r = self.client.post("/connexion/verification/", {"code": bon})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        da.refresh_from_db()
        # Rejeu du même code refusé.
        self.client.logout()
        self.client.post("/connexion/", {"username": "camille", "password": MDP})
        r = self.client.post("/connexion/verification/", {"code": bon})
        self.assertContains(r, "Code incorrect")

    def test_code_de_secours_a_usage_unique(self):
        _secret, codes = self._activer()
        self.client.post("/connexion/", {"username": "camille", "password": MDP})
        r = self.client.post("/connexion/verification/", {"code": codes[0].upper().replace("-", " ")})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.client.logout()
        self.client.post("/connexion/", {"username": "camille", "password": MDP})
        r = self.client.post("/connexion/verification/", {"code": codes[0]})
        self.assertContains(r, "Code incorrect")

    def test_lien_de_connexion_demande_aussi_le_code(self):
        self._activer()
        self.client.post("/connexion/lien/", {"email": "camille@exemple.fr"})
        r = self.client.post(_lien(mail.outbox[-1].body))
        self.assertRedirects(r, "/connexion/verification/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_secret_chiffre_en_base(self):
        secret, _codes = self._activer()
        self.assertNotIn(secret, AppAuthentification.objects.get().secret_chiffre)

    def test_obligatoire(self):
        self.client.force_login(self.user)
        with override_settings(PSA_MFA_OBLIGATOIRE=True):
            r = self.client.get("/clients/")
            self.assertRedirects(r, "/preferences/securite/", fetch_redirect_response=False)
            self.assertEqual(self.client.get("/preferences/securite/").status_code, 200)

    def test_compte_fournisseur_non_concerne(self):
        ak = get_user_model().objects.create_user("ak-abc", "ak@exemple.fr", is_staff=True)
        self.client.force_login(ak)
        with override_settings(PSA_MFA_OBLIGATOIRE=True):
            self.assertEqual(self.client.get("/clients/").status_code, 200)
            self.assertContains(self.client.get("/preferences/securite/"), "fournisseur d")
