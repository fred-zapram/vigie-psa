"""Plusieurs méthodes de double authentification : applications (TOTP) et clés d'accès (WebAuthn)."""
import json
import re
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from comptes import methodes, totp
from comptes.models import AppAuthentification, CleAcces, DoubleAuthentification

MDP = "une phrase assez longue 42"


@override_settings(PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class MethodesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("camille", "camille@exemple.fr", MDP, is_staff=True)
        self.client.force_login(self.user)

    def ajouter_app(self, nom):
        self.client.get("/preferences/securite/")
        secret = self.client.session["comptes_mfa_secret"]
        r = self.client.post("/preferences/securite/activer/", {"nom": nom, "code": totp.code(secret, totp.pas_courant())})
        return secret, r

    def confirmer(self):
        return self.client.post("/preferences/securite/confirmer/", {"password": MDP})

    def test_deux_applications_et_codes_de_secours_une_fois(self):
        s1, r = self.ajouter_app("iPhone")
        self.assertRedirects(r, "/preferences/securite/#codes-secours", fetch_redirect_response=False)
        page = self.client.get("/preferences/securite/").content.decode()
        self.assertEqual(len(re.findall(r"<code>[a-z0-9]{5}-[a-z0-9]{5}</code>", page)), totp.NB_CODES_SECOURS)
        # Deuxième méthode : confirmation du mot de passe demandée.
        _s2, r = self.ajouter_app("1Password")
        self.assertEqual(AppAuthentification.objects.count(), 1)
        self.confirmer()
        s2, r = self.ajouter_app("1Password")
        self.assertRedirects(r, "/preferences/securite/#double-authentification", fetch_redirect_response=False)
        self.assertEqual(list(AppAuthentification.objects.values_list("nom", flat=True)), ["iPhone", "1Password"])
        page = self.client.get("/preferences/securite/")
        self.assertContains(page, "1Password")
        # Connexion : le code de l'une ou de l'autre passe.
        self.client.logout()
        for secret in (s1, s2):
            self.client.post("/connexion/", {"username": "camille", "password": MDP})
            r = self.client.post("/connexion/verification/", {"code": totp.code(secret, totp.pas_courant() + 1)})
            self.assertRedirects(r, "/", fetch_redirect_response=False)
            self.client.logout()

    def test_mauvais_mot_de_passe_de_confirmation(self):
        self.ajouter_app("iPhone")
        self.client.logout()
        self.client.force_login(self.user)
        r = self.client.post("/preferences/securite/confirmer/", {"password": "faux"}, follow=True)
        self.assertContains(r, "Mot de passe incorrect")
        self.assertContains(r, "confirmez votre mot de passe")

    def test_retirer_jusqu_a_desactiver(self):
        self.ajouter_app("iPhone")
        self.confirmer()
        self.ajouter_app("Mac")
        a1, a2 = AppAuthentification.objects.all()
        self.client.post(f"/preferences/securite/app/{a1.pk}/retirer/")
        self.assertTrue(DoubleAuthentification.objects.get(utilisateur=self.user).active)
        self.client.post(f"/preferences/securite/app/{a2.pk}/retirer/")
        self.assertFalse(DoubleAuthentification.objects.exists())

    def test_retirer_demande_une_confirmation_recente(self):
        self.ajouter_app("iPhone")
        self.client.logout()
        self.client.force_login(self.user)
        a = AppAuthentification.objects.get()
        self.client.post(f"/preferences/securite/app/{a.pk}/retirer/")
        self.assertTrue(AppAuthentification.objects.exists())

    def test_derniere_methode_gardee_si_obligatoire(self):
        self.ajouter_app("iPhone")
        a = AppAuthentification.objects.get()
        with override_settings(PSA_MFA_OBLIGATOIRE=True):
            self.client.post(f"/preferences/securite/app/{a.pk}/retirer/")
        self.assertTrue(AppAuthentification.objects.exists())

    def test_on_ne_retire_pas_la_methode_d_un_autre(self):
        autre = get_user_model().objects.create_user("sam", "sam@exemple.fr", MDP, is_staff=True)
        a = AppAuthentification.objects.create(utilisateur=autre, nom="x", secret_chiffre=totp.chiffrer(totp.nouveau_secret()))
        r = self.client.post(f"/preferences/securite/app/{a.pk}/retirer/")
        self.assertEqual(r.status_code, 404)

    def test_ajout_cle_d_acces(self):
        r = self.client.get("/preferences/securite/cle/options/", HTTP_HOST="app.exemple.fr")
        options = json.loads(r.content)
        self.assertEqual(options["rp"]["id"], "app.exemple.fr")
        verifiee = SimpleNamespace(credential_id=b"\x01\x02cle", credential_public_key=b"pub", sign_count=0)
        with mock.patch("webauthn.verify_registration_response", return_value=verifiee) as v:
            r = self.client.post("/preferences/securite/cle/", json.dumps({
                "nom": "MacBook", "reponse": {"id": "AQJjbGU", "response": {"transports": ["internal", "hybrid"]}}}),
                content_type="application/json", HTTP_HOST="app.exemple.fr")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(v.call_args.kwargs["expected_origin"], "http://app.exemple.fr")
        cle = CleAcces.objects.get()
        self.assertEqual((cle.nom, cle.identifiant, cle.transports), ("MacBook", "AQJjbGU", ["internal", "hybrid"]))
        self.assertTrue(DoubleAuthentification.objects.get(utilisateur=self.user).active)
        self.assertIn("#codes-secours", json.loads(r.content)["suivant"])
        # Le défi ne sert qu'une fois ; une deuxième clé demande la confirmation du mot de passe.
        with mock.patch("webauthn.verify_registration_response", return_value=verifiee):
            r = self.client.post("/preferences/securite/cle/", json.dumps({"reponse": {}}),
                                 content_type="application/json", HTTP_HOST="app.exemple.fr")
        self.assertEqual(r.status_code, 403)
        self.confirmer()
        with mock.patch("webauthn.verify_registration_response", return_value=verifiee):
            r = self.client.post("/preferences/securite/cle/", json.dumps({"reponse": {}}),
                                 content_type="application/json", HTTP_HOST="app.exemple.fr")
        self.assertEqual(r.status_code, 400)

    def test_connexion_avec_cle(self):
        DoubleAuthentification.objects.create(utilisateur=self.user, active=True)
        CleAcces.objects.create(utilisateur=self.user, nom="YubiKey", identifiant="AQJjbGU", cle_publique=b"pub", compteur=3)
        self.client.logout()
        self.client.post("/connexion/", {"username": "camille", "password": MDP})
        r = self.client.get("/connexion/verification/")
        self.assertContains(r, "Utiliser ma clé d'accès")
        options = json.loads(self.client.get("/connexion/verification/cle/options/").content)
        self.assertEqual([c["id"] for c in options["allowCredentials"]], ["AQJjbGU"])
        # Clé refusée : pas de session.
        with mock.patch("webauthn.verify_authentication_response", side_effect=ValueError("signature")):
            r = self.client.post("/connexion/verification/cle/", json.dumps({"id": "AQJjbGU"}), content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.client.get("/connexion/verification/cle/options/")
        with mock.patch("webauthn.verify_authentication_response", return_value=SimpleNamespace(new_sign_count=4)) as v:
            r = self.client.post("/connexion/verification/cle/", json.dumps({"id": "AQJjbGU"}), content_type="application/json")
        self.assertEqual(json.loads(r.content)["suivant"], "/")
        self.assertEqual(v.call_args.kwargs["credential_current_sign_count"], 3)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)
        self.assertEqual(CleAcces.objects.get().compteur, 4)

    def test_cle_d_un_autre_compte_refusee(self):
        autre = get_user_model().objects.create_user("sam", "sam@exemple.fr", MDP, is_staff=True)
        CleAcces.objects.create(utilisateur=autre, nom="x", identifiant="AUTRE", cle_publique=b"p")
        DoubleAuthentification.objects.create(utilisateur=self.user, active=True)
        CleAcces.objects.create(utilisateur=self.user, nom="YubiKey", identifiant="MIENNE", cle_publique=b"p")
        self.client.logout()
        self.client.post("/connexion/", {"username": "camille", "password": MDP})
        self.client.get("/connexion/verification/cle/options/")
        with mock.patch("webauthn.verify_authentication_response", return_value=SimpleNamespace(new_sign_count=1)):
            r = self.client.post("/connexion/verification/cle/", json.dumps({"id": "AUTRE"}), content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertNotIn("_auth_user_id", self.client.session)


class MigrationTests(TestCase):
    def test_reprise_de_l_ancienne_application(self):
        from importlib import import_module
        mig = import_module("comptes.migrations.0003_plusieurs_methodes")
        self.assertTrue(callable(mig.reprendre_apps))
