"""Connexion des clients au portail par OpenID : les sessions déjà ouvertes restent valables."""
from django.contrib.auth import get_user
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from support.oidc import PortailBackend

BACKEND = "support.oidc.PortailBackend"


@override_settings(AUTHENTICATION_BACKENDS=[BACKEND],
                   SUPPORT_OIDC_RP_CLIENT_ID="x", SUPPORT_OIDC_RP_CLIENT_SECRET="y",
                   SUPPORT_OIDC_OP_TOKEN_ENDPOINT="https://idp/t", SUPPORT_OIDC_OP_USER_ENDPOINT="https://idp/u",
                   SUPPORT_OIDC_OP_JWKS_ENDPOINT="https://idp/j")
class SessionsPortailTests(TestCase):
    claims = {"sub": "client1", "email": "sophie@duval.fr", "name": "Sophie Duval"}

    def setUp(self):
        self.b = PortailBackend()

    def test_une_connexion_ne_ferme_pas_les_autres_sessions(self):
        ordinateur, telephone = Client(), Client()
        ordinateur.force_login(self.b.create_user(self.claims), backend=BACKEND)
        telephone.force_login(self.b.update_user(self.b.filter_users_by_claims(self.claims).get(), self.claims),
                              backend=BACKEND)
        self.assertTrue(get_user(telephone).is_authenticated)
        self.assertTrue(get_user(ordinateur).is_authenticated)

    def test_un_mot_de_passe_utilisable_est_retire(self):
        u = self.b.create_user(self.claims)
        u.set_password("un-mot-de-passe-local")
        u.save()
        self.b.update_user(u, self.claims)
        self.assertFalse(User.objects.get(pk=u.pk).has_usable_password())
