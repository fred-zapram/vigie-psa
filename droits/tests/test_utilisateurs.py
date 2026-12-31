"""Réglages > Utilisateurs : invitation, désactivation, groupes locaux, garde-fous."""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from comptes.models import AppAuthentification, CleAcces, DoubleAuthentification
from droits.models import GroupeAuthentik, Module
from droits.modules import modules_de

User = get_user_model()
MDP = "une phrase assez longue 42"


@override_settings(OIDC_ACTIVE=False, PSA_CONNEXION_PAR_MAIL=True, PSA_MFA_OBLIGATOIRE=False)
class UtilisateursSansFournisseurTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("alex", "alex@exemple.fr", MDP, is_staff=True, is_superuser=True,
                                              first_name="Alex")
        self.client.force_login(self.admin)
        self.it = GroupeAuthentik.objects.get(nom="IT")

    def inviter(self, **en_plus):
        donnees = {"first_name": "Dominique", "last_name": "Morel", "email": "Dominique@Exemple.fr",
                   "groupes": [str(self.it.pk)], **en_plus}
        return self.client.post("/reglages/utilisateurs/inviter/", donnees)

    def test_reserve_aux_administrateurs(self):
        simple = User.objects.create_user("sam", "sam@exemple.fr", MDP, is_staff=True)
        self.client.force_login(simple)
        self.assertEqual(self.client.get("/reglages/utilisateurs/").status_code, 403)
        self.assertEqual(self.client.post("/reglages/utilisateurs/inviter/", {}).status_code, 403)

    def test_liste_et_lien_dans_le_menu(self):
        r = self.client.get("/reglages/utilisateurs/")
        self.assertContains(r, "Inviter un collègue")
        self.assertContains(self.client.get("/reglages/"), 'href="/reglages/utilisateurs/"')

    def test_invitation_puis_mot_de_passe_choisi(self):
        r = self.inviter()
        u = User.objects.get(username="dominique@exemple.fr")
        self.assertRedirects(r, f"/reglages/utilisateurs/{u.pk}/", fetch_redirect_response=False)
        self.assertTrue(u.is_staff and u.is_active and not u.is_superuser)
        self.assertFalse(u.has_usable_password())
        self.assertEqual(list(u.groupes_authentik.all()), [self.it])
        self.assertIn("support", modules_de(u))
        self.assertTrue(u.has_perm("clients.change_client"))  # groupe « Équipe CRM »
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("vous invite", mail.outbox[0].body)
        self.assertIn("7 jours", mail.outbox[0].body)
        self.assertContains(self.client.get("/reglages/utilisateurs/?etat=invite"), "Invitation envoyée")

        lien = re.search(r"https?://\S+", mail.outbox[0].body).group(0)
        self.client.logout()
        r = self.client.get(lien)
        self.assertEqual(r.status_code, 302)
        r = self.client.post(r["Location"], {"new_password1": MDP, "new_password2": MDP})
        self.assertRedirects(r, "/connexion/", fetch_redirect_response=False)
        u.refresh_from_db()
        self.assertTrue(u.check_password(MDP))
        # Usage unique : le même lien ne sert plus.
        r = self.client.get(lien, follow=True)
        self.assertContains(r, "lien")
        self.assertFalse(r.context.get("validlink", False))

    def test_lien_invitation_mort_apres_une_connexion(self):
        self.inviter()
        u = User.objects.get(username="dominique@exemple.fr")
        lien = re.search(r"https?://\S+", mail.outbox[0].body).group(0)
        from django.utils import timezone
        u.last_login = timezone.now()
        u.save()
        self.client.logout()
        r = self.client.get(lien, follow=True)
        self.assertFalse(r.context.get("validlink", False))

    def test_adresse_deja_prise(self):
        r = self.inviter(email="alex@exemple.fr")
        self.assertContains(r, "Un compte utilise déjà cette adresse.")
        self.assertEqual(len(mail.outbox), 0)

    def test_desactiver_coupe_la_session_et_reactiver(self):
        self.inviter()
        u = User.objects.get(username="dominique@exemple.fr")
        u.set_password(MDP)
        u.save()
        autre = self.client_class()
        autre.force_login(u, backend="comptes.connexion.BackendLocal")
        self.assertEqual(autre.get("/").status_code, 200)
        self.client.post(f"/reglages/utilisateurs/{u.pk}/action/", {"action": "desactiver"})
        u.refresh_from_db()
        self.assertFalse(u.is_active)
        self.assertNotEqual(autre.get("/").status_code, 200)
        self.assertEqual(modules_de(u), frozenset())
        self.assertContains(self.client.get("/reglages/utilisateurs/?etat=desactive"), "Dominique Morel")
        self.client.post(f"/reglages/utilisateurs/{u.pk}/action/", {"action": "reactiver"})
        u.refresh_from_db()
        self.assertTrue(u.is_active)

    def test_garde_fous(self):
        self.client.post(f"/reglages/utilisateurs/{self.admin.pk}/action/", {"action": "desactiver"})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        r = self.client.post(f"/reglages/utilisateurs/{self.admin.pk}/", {
            "first_name": "Alex", "last_name": "", "email": "alex@exemple.fr"}, follow=True)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)
        # Un second administrateur ne peut pas retirer le seul autre… sauf s'il en reste un.
        bea = User.objects.create_user("bea", "bea@exemple.fr", MDP, is_staff=True, is_superuser=True)
        self.client.post(f"/reglages/utilisateurs/{bea.pk}/", {"first_name": "Béa", "last_name": "", "email": "bea@exemple.fr"})
        bea.refresh_from_db()
        self.assertFalse(bea.is_superuser)

    def test_modifier_groupes_et_nom(self):
        u = User.objects.create_user("sam", "sam@exemple.fr", MDP, is_staff=True)
        office = GroupeAuthentik.objects.get(nom="Office")
        self.client.post(f"/reglages/utilisateurs/{u.pk}/", {"first_name": "Sam", "last_name": "Roux",
                                                            "email": "sam@exemple.fr", "groupes": [str(office.pk)]})
        u.refresh_from_db()
        self.assertEqual(u.get_full_name(), "Sam Roux")
        self.assertIn("produits", modules_de(u))
        self.assertNotIn("support", modules_de(u))

    def test_reinitialiser_double_authentification(self):
        u = User.objects.create_user("sam", "sam@exemple.fr", MDP, is_staff=True)
        DoubleAuthentification.objects.create(utilisateur=u, active=True)
        AppAuthentification.objects.create(utilisateur=u, nom="iPhone", secret_chiffre="x")
        CleAcces.objects.create(utilisateur=u, nom="YubiKey", identifiant="abc", cle_publique=b"x")
        self.client.post(f"/reglages/utilisateurs/{u.pk}/action/", {"action": "mfa"})
        self.assertFalse(DoubleAuthentification.objects.filter(utilisateur=u).exists())
        self.assertFalse(AppAuthentification.objects.filter(utilisateur=u).exists())
        self.assertFalse(CleAcces.objects.filter(utilisateur=u).exists())

    def test_renvoyer_invitation(self):
        self.inviter()
        u = User.objects.get(username="dominique@exemple.fr")
        self.client.post(f"/reglages/utilisateurs/{u.pk}/action/", {"action": "inviter"})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("vous invite", mail.outbox[1].body)

    @override_settings(PSA_MAIL_REGLE=False)
    def test_sans_serveur_d_envoi_le_lien_d_invitation_se_copie(self):
        r = self.inviter()
        u = User.objects.get(username="dominique@exemple.fr")
        self.assertEqual(len(mail.outbox), 0)
        page = self.client.get(r.url)
        self.assertContains(page, "Aucun serveur d'envoi n'est réglé")
        self.assertNotContains(page, "Renvoyer l'invitation")
        lien = page.context["lien_invitation"]
        self.assertContains(page, "Copier le lien")
        self.client.logout()
        r = self.client.get(lien, follow=True)
        self.assertTrue(r.context["validlink"])
        self.client.post(r.redirect_chain[-1][0], {"new_password1": MDP, "new_password2": MDP})
        u.refresh_from_db()
        self.assertTrue(u.check_password(MDP))
        # Le compte a son mot de passe : la fiche ne montre plus de lien.
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(f"/reglages/utilisateurs/{u.pk}/").context["lien_invitation"], "")

    def test_groupe_local_cree_depuis_droits(self):
        r = self.client.get("/reglages/droits/")
        self.assertNotContains(r, "Synchroniser avec Authentik")
        self.assertContains(r, "Nouveau groupe")
        self.client.post("/reglages/droits/groupe/", {"nom": "  Commerciaux  "})
        self.assertTrue(GroupeAuthentik.objects.filter(nom="Commerciaux").exists())
        self.assertContains(self.client.get("/reglages/utilisateurs/inviter/"), "Commerciaux")

    def test_fournisseur_comptes_ak_non_modifiables(self):
        u = User.objects.create_user("ak-abc", "jp@exemple.fr", is_staff=True, first_name="JP")
        r = self.client.post(f"/reglages/utilisateurs/{u.pk}/", {"first_name": "Pirate", "email": "x@exemple.fr"})
        u.refresh_from_db()
        self.assertEqual(u.first_name, "JP")
        self.client.post(f"/reglages/utilisateurs/{u.pk}/action/", {"action": "inviter"})
        self.assertEqual(len(mail.outbox), 0)


@override_settings(OIDC_ACTIVE=True, OIDC_RP_CLIENT_ID="x", OIDC_RP_CLIENT_SECRET="y",
                   AUTHENTICATION_BACKENDS=["comptes.oidc.AuthentikBackend", "comptes.connexion.BackendLocal"])
class UtilisateursAvecFournisseurTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("ak-admin", "admin@exemple.fr", is_staff=True, is_superuser=True)
        self.client.force_login(self.admin)

    def test_liste_explique_le_fournisseur(self):
        r = self.client.get("/reglages/utilisateurs/")
        self.assertContains(r, "Authentik")
        self.assertNotContains(r, "Inviter un collègue")

    def test_desactiver_un_compte_du_fournisseur_coupe_sa_session(self):
        jp = User.objects.create_user("ak-jp", "jp@exemple.fr", is_staff=True)
        autre = self.client_class()
        autre.force_login(jp, backend="comptes.oidc.AuthentikBackend")
        self.assertEqual(autre.get("/").status_code, 200)
        self.client.post(f"/reglages/utilisateurs/{jp.pk}/action/", {"action": "desactiver"})
        self.assertNotEqual(autre.get("/").status_code, 200)

    def test_pas_de_groupe_local(self):
        self.client.post("/reglages/droits/groupe/", {"nom": "Commerciaux"})
        self.assertFalse(GroupeAuthentik.objects.filter(nom="Commerciaux").exists())
