"""Clé d'API Mosyle de chaque client : lecture dans 1Password, états, écran. Aucun appel réseau."""
import io
import json
import os
from unittest import mock
from urllib.error import HTTPError

from django.contrib.auth.models import User
from django.core import serializers
from django.test import SimpleTestCase, TestCase, override_settings

from clients.models import Client
from documentation.onepassword import ChampElement, ErreurConnect
from droits.models import GroupeAuthentik
from integrations.execution import lancer, tester
from integrations.models import Integration, LienExterne
from integrations.registre import connecteur
from integrations_mosyle import api, cles
from integrations_mosyle.models import CleMosyle, LienMosyle

from .test_mosyle import FauxMosyle, activer, appareil, champ, faux_connect

JETON, MDP, EMAIL = "jeton-secret-123", "mdp-secret-456", "vigie@ferme.example"
SANS_SOCIETE = {"INTEGRATION_MOSYLE_JETON": "", "INTEGRATION_MOSYLE_MOT_DE_PASSE": ""}
CONNECT = {"ONEPASSWORD_CONNECT_URL": "http://op.example", "ONEPASSWORD_CONNECT_JETON": "op"}


def c(id_, libelle, valeur, masque=True):
    return ChampElement(id=id_, libelle=libelle, masque=masque, valeur=valeur)


def identifiant_api(mot_de_passe=MDP, utilisateur="nom d'utilisateur", identifiant="identifiant"):
    """L'élément tel que l'application le crée : modèle « Identifiant API » + un champ mot de passe."""
    champs = [champ("username", utilisateur, EMAIL, "STRING"), champ("credential", identifiant, JETON),
              champ("type", "type", "bearer", "MENU")]
    return champs + ([champ("x9k2", "mot de passe", mot_de_passe)] if mot_de_passe else [])


class LectureDesChampsTests(SimpleTestCase):
    def lus(self, *champs):
        ids = cles.identifiants(champs)
        return ids.jeton_acces, ids.email, ids.mot_de_passe

    def test_modele_identifiant_api_en_francais_et_en_anglais(self):
        for utilisateur, credential, mdp in (("nom d'utilisateur", "identifiant", "mot de passe"),
                                             ("username", "credential", "password")):
            with self.subTest(credential):
                self.assertEqual(self.lus(c("username", utilisateur, EMAIL, False), c("credential", credential, JETON),
                                          c("abc", mdp, MDP)), (JETON, EMAIL, MDP))

    def test_champ_ajoute_sans_nom_reconnu(self):
        self.assertEqual(self.lus(c("username", "", EMAIL, False), c("credential", "", JETON), c("abc", "Admin", MDP)),
                         (JETON, EMAIL, MDP))

    def test_modele_connexion_avec_jeton_ajoute(self):
        self.assertEqual(self.lus(c("username", "username", EMAIL, False), c("password", "password", MDP),
                                  c("abc", "Clé Mosyle", JETON)), (JETON, EMAIL, MDP))

    def test_mot_de_passe_mis_dans_credential(self):
        self.assertEqual(self.lus(c("username", "username", EMAIL, False), c("credential", "credential", MDP),
                                  c("abc", "Access Token", JETON)), (JETON, EMAIL, MDP))

    def test_noms_avec_accents_casse_et_separateurs(self):
        self.assertEqual(self.lus(c("a", "Jeton d'accès", JETON), c("b", "MOT_DE_PASSE", MDP),
                                  c("c", "E-mail", EMAIL, False)), (JETON, EMAIL, MDP))

    def test_nom_d_utilisateur_qui_n_est_pas_un_email(self):
        self.assertEqual(self.lus(c("username", "username", "Vigie PSA", False), c("credential", "", JETON),
                                  c("m", "contact", EMAIL, False), c("p", "password", MDP)), (JETON, EMAIL, MDP))

    def test_dans_le_doute_rien_n_est_devine(self):
        jeton, _email, mdp = self.lus(c("a", "Secret A", "aaa"), c("b", "Secret B", "bbb"))
        self.assertEqual((jeton, mdp), ("", ""))

    def test_espaces_de_copier_coller_retires(self):
        self.assertEqual(self.lus(c("username", "", f" {EMAIL}\n", False), c("credential", "", f"{JETON}\n"),
                                  c("p", "password", f"{MDP} ")), (JETON, EMAIL, MDP))

    def test_adresse_limitee_a_mosyle(self):
        def url(valeur):
            return cles.identifiants([c("hostname", "nom d'hôte", valeur, False)]).url
        self.assertEqual(url("managerapi.mosyle.com"), "https://managerapi.mosyle.com/v2")
        self.assertEqual(url("https://businessapi.mosyle.com/v1/"), "https://businessapi.mosyle.com/v1")
        for ailleurs in ("https://pirate.example/v1", "http://businessapi.mosyle.com.pirate.example", "mybusiness.mosyle.com"):
            self.assertEqual(url(ailleurs), api.URL_PAR_DEFAUT)

    def test_les_valeurs_ne_sortent_pas_dans_un_repr(self):
        champs = [c("credential", "", JETON), c("p", "password", MDP)]
        self.assertNotIn(JETON, repr(champs) + repr(cles.identifiants(champs)))
        self.assertNotIn(MDP, repr(champs) + repr(cles.identifiants(champs)))


@override_settings(**CONNECT, INTEGRATIONS_SYNCHRO_EN_FOND=False)
@mock.patch.dict(os.environ, SANS_SOCIETE)
class Base(TestCase):
    def setUp(self):
        activer()
        Integration.objects.filter(code="mosyle").update(reglages={"url_api": "https://mosyle.example/v1"})
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        self.garage = Client.objects.create(nom="Garage Martin", statut="client")
        self.coffres = {f"{self.ferme.code_client} - Ferme": {"API - Mosyle - Ferme des Trois Chênes": identifiant_api()},
                        f"{self.garage.code_client} - Garage Martin": {"Serveur - NAS-01 - Admin": []}}
        self.faux = FauxMosyle({"mac": [appareil("1", "Mac accueil")]})

    def brancher(self):
        a = mock.patch("documentation.onepassword._api", side_effect=faux_connect(self.coffres))
        b = mock.patch.object(api, "urlopen", self.faux)
        self.connect = a.start()
        b.start()
        self.addCleanup(a.stop)
        self.addCleanup(b.stop)


class EtatsTests(Base):
    def etat(self, client):
        return CleMosyle.objects.get(client=client)

    def test_relire_tout_sans_appeler_mosyle(self):
        self.brancher()
        journal = lancer(connecteur("mosyle"), "cles")
        self.assertEqual((journal.statut, journal.mis_a_jour), ("ok", 2))
        ferme = self.etat(self.ferme)
        self.assertEqual((ferme.etat, ferme.element, ferme.test), ("prete", "API - Mosyle - Ferme des Trois Chênes", ""))
        garage = self.etat(self.garage)
        self.assertEqual((garage.etat, garage.element), ("absente", "API - Mosyle - Garage Martin"))
        self.assertEqual(self.faux.appels, [])
        listes = [a for a in self.connect.call_args_list if a.args == ("/v1/vaults",)]
        self.assertEqual(len(listes), 1, "la liste des coffres n'est lue qu'une fois")

    def test_mot_de_passe_oublie(self):
        self.coffres[f"{self.ferme.code_client} - Ferme"]["API - Mosyle - Ferme des Trois Chênes"] = identifiant_api(mot_de_passe="")
        self.brancher()
        cle = cles.relire(self.ferme)
        self.assertEqual((cle.etat, cle.manquants), ("incomplete", ["mot_de_passe"]))
        self.assertIn("mot de passe", cle.libelles_manquants)

    def test_titres_reconnus(self):
        nom = f"{self.ferme.code_client} - Ferme"
        for titre in ("API - Mosyle - Ferme des Trois Chênes", "API - Mosyle - Ancien nom", "API - Mosyle", "Mosyle API", "api-mosyle", "Clé API Mosyle Ferme"):
            with self.subTest(titre):
                self.coffres[nom] = {titre: identifiant_api(), "Apple - ABM": []}
                self.brancher()
                self.assertEqual(cles.lire(self.ferme).etat, "prete")

    def test_deux_elements_possibles(self):
        self.coffres[f"{self.ferme.code_client} - Ferme"] = {"API Mosyle 1": identifiant_api(), "API Mosyle 2": identifiant_api()}
        self.brancher()
        lecture = cles.lire(self.ferme)
        self.assertEqual(lecture.etat, "incomplete")
        self.assertIn("API Mosyle 2", lecture.precision)

    def test_coffre_rattache_par_le_connecteur_1password(self):
        self.coffres = {"Ancien nom": {"API - Mosyle": identifiant_api()}}
        self.brancher()
        self.assertEqual(cles.lire(self.ferme).etat, "sans_coffre")
        LienExterne.objects.create(integration="onepassword", genre="coffre", client=self.ferme, id_externe="0")
        self.assertEqual(cles.lire(self.ferme).etat, "prete")

    def test_panne_de_1password(self):
        with mock.patch("documentation.onepassword._api", side_effect=ErreurConnect("Serveur injoignable.")):
            self.assertEqual(cles.relire(self.ferme).etat, "illisible")
            self.assertEqual(lancer(connecteur("mosyle"), "cles").statut, "erreur")

    @override_settings(ONEPASSWORD_CONNECT_URL="", ONEPASSWORD_CONNECT_JETON="")
    def test_sans_1password_la_tache_planifiee_n_est_pas_en_erreur(self):
        self.assertEqual(lancer(connecteur("mosyle"), "cles").statut, "ok")
        self.assertFalse(CleMosyle.objects.exists())

    def test_aucune_valeur_en_base(self):
        self.brancher()
        cles.tester(self.ferme)
        self.assertEqual(self.etat(self.ferme).test, "ok")
        vide = serializers.serialize("json", [*CleMosyle.objects.all(), *Integration.objects.all()])
        for valeur in (JETON, MDP, EMAIL):
            self.assertNotIn(valeur, vide)

    def test_la_synchro_met_l_etat_a_jour(self):
        LienMosyle.objects.create(client=self.ferme, mode="dedie")
        self.brancher()
        journal = lancer(connecteur("mosyle"), "appareils")
        self.assertEqual((journal.statut, self.ferme.appareils_mosyle.count()), ("ok", 1), journal.message)
        self.assertEqual(self.etat(self.ferme).test, "ok")


class TestDeConnexionTests(Base):
    def test_msp_sans_client_relie(self):
        self.brancher()
        ok, message = tester(connecteur("mosyle"))
        self.assertTrue(ok, message)
        self.assertIn("2 coffres visibles", message)

    def test_msp_essaie_le_compte_de_chaque_client(self):
        LienMosyle.objects.create(client=self.ferme, mode="dedie")
        self.brancher()
        ok, message = tester(connecteur("mosyle"))
        self.assertTrue(ok, message)
        self.assertIn("1 sur 1", message)
        LienMosyle.objects.create(client=self.garage, mode="dedie")
        ok, message = tester(connecteur("mosyle"))
        self.assertFalse(ok)
        self.assertIn("1 sur 2", message)
        self.assertIn("Garage Martin", message)

    def test_compte_de_la_societe_a_moitie_rempli(self):
        Integration.objects.filter(code="mosyle").update(reglages={"email": "it@societe.example"})
        ok, message = tester(connecteur("mosyle"))
        self.assertFalse(ok)
        self.assertIn("jeton d'accès, mot de passe", message)

    def refuser(self, chemin, corps):
        vrai = self.faux

        def repondre(req, timeout=None):
            if req.full_url.endswith(chemin):
                raise HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(corps))
            return vrai(req, timeout)
        self.faux = repondre
        self.brancher()
        return cles.tester(self.ferme)

    def test_refus_de_connexion_avec_la_reponse_de_mosyle(self):
        cle = self.refuser("login", json.dumps({"error": f"Unauthorized {JETON}"}).encode())
        self.assertEqual((cle.etat, cle.test), ("prete", "erreur"))
        self.assertIn("même compte Mosyle", cle.test_message)
        self.assertIn("Unauthorized", cle.test_message)
        self.assertNotIn(JETON, cle.test_message)

    def test_connexion_acceptee_mais_droits_insuffisants(self):
        self.assertIn("droits du rôle", self.refuser("devices", b"").test_message)

    def test_jeton_mal_recopie(self):
        with self.assertRaisesMessage(api.ErreurMosyle, "mal recopié"):
            api.ClientMosyle(api.Identifiants("jeton coupé", EMAIL, MDP))


class EcranClesTests(Base):
    def setUp(self):
        super().setUp()
        camille = User.objects.create_user("camille", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(camille)
        self.client.force_login(camille)

    def test_liste_puis_test_puis_lien(self):
        self.brancher()
        page = self.client.get("/integrations/mosyle/cles/")
        self.assertContains(page, "Ferme des Trois Chênes")
        self.assertContains(page, "Garage Martin")
        self.assertContains(page, "Jamais vérifiée", count=2)
        self.assertFalse(self.connect.called, "la page ne lit que la base")

        self.client.post("/integrations/mosyle/cles/relire/")
        self.assertContains(self.client.get("/integrations/mosyle/cles/"), "Prête, à tester")
        page = self.client.post(f"/integrations/mosyle/cles/{self.ferme.pk}/tester/", follow=True)
        self.assertContains(page, "Connexion réussie")
        for valeur in (JETON, MDP, EMAIL):
            self.assertNotContains(page, valeur)

        page = self.client.post(f"/integrations/mosyle/cles/{self.ferme.pk}/relier/", follow=True)
        self.assertEqual(LienMosyle.objects.get().mode, "dedie")
        self.assertEqual(self.ferme.appareils_mosyle.count(), 1)

    def test_relier_exige_une_cle_acceptee(self):
        self.brancher()
        cles.relire(self.ferme)
        self.assertEqual(self.client.post(f"/integrations/mosyle/cles/{self.ferme.pk}/relier/").status_code, 404)

    def test_vues_et_recherche(self):
        self.brancher()
        lancer(connecteur("mosyle"), "cles")
        page = self.client.get("/integrations/mosyle/cles/?vue=a_tester")
        self.assertContains(page, "Ferme des Trois")
        self.assertNotContains(page, "Garage Martin")
        self.assertNotContains(self.client.get("/integrations/mosyle/cles/?q=garage"), "Ferme des Trois")

    def test_compte_de_la_societe_et_prospects(self):
        LienMosyle.objects.create(client=self.garage)
        Client.objects.create(nom="Futur client", statut="prospect")
        page = self.client.get("/integrations/mosyle/cles/")
        self.assertContains(page, "dans le compte de la société")
        self.assertNotContains(page, "Futur client")

    def test_reserve_au_module_support(self):
        self.client.force_login(User.objects.create_user("commercial", password="x", is_staff=True))
        self.assertEqual(self.client.get("/integrations/mosyle/cles/").status_code, 403)

    def test_resume_sur_la_configuration(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        page = self.client.get("/reglages/integrations/mosyle/")
        self.assertContains(page, "Clés API des clients")
        self.assertContains(page, "/integrations/mosyle/cles/")
