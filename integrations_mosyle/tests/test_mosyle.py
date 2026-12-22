"""Connecteur Mosyle : toutes les réponses de l'API sont simulées (aucun appel réseau)."""
import io
import json
from dataclasses import replace
from unittest import mock
from urllib.error import HTTPError

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

import os

from clients.models import Client
from droits.models import GroupeAuthentik
from integrations.execution import lancer, tester
from integrations.models import Integration
from integrations.registre import connecteur
from integrations_mosyle import api
from integrations_mosyle.models import AppareilMosyle, LienMosyle

IDS = api.Identifiants(jeton_acces="jeton-test", email="admin@exemple.example", mot_de_passe="mdp-test",
                       url="https://mosyle.example/v1")
SECRETS = {"INTEGRATION_MOSYLE_JETON": "jeton-test", "INTEGRATION_MOSYLE_MOT_DE_PASSE": "mdp-test"}


def activer():
    Integration.objects.update_or_create(code="mosyle", defaults={
        "active": True, "reglages": {"url_api": "https://mosyle.example/v1", "email": "admin@exemple.example"}})


class Reponse:
    def __init__(self, corps, entetes=None):
        self._brut = json.dumps(corps).encode()
        self.headers = entetes or {}

    def read(self):
        return self._brut

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def appareil(udid, nom, tags="", os_="mac", **autres):
    return {"deviceudid": udid, "serial_number": f"SN{udid}", "device_name": nom, "model_name": "MacBook Air",
            "os": os_, "osversion": "15.2", "tags": tags, "date_last_beat": "1795000000",
            "is_supervised": "true", "username": "Julien Morel", "available_disk": "120.456",
            "total_disk": "256", "battery": "0.87", **autres}


class FauxMosyle:
    """Simule l'API : /login renvoie un JWT en en-tête, la liste des appareils pagine par système.

    Comme la vraie : Business (défaut) répond sur /devices avec « operation », Manager sur /listdevices ;
    une colonne inconnue fait échouer l'appel."""

    def __init__(self, appareils_par_os=None, forme_liste=True, refuser_login=False,
                 manager=False, inconnues=()):
        self.par_os = appareils_par_os or {}
        self.forme_liste = forme_liste
        self.refuser_login = refuser_login
        self.manager = manager
        self.inconnues = set(inconnues)
        self.appels = []

    def __call__(self, req, timeout=None):
        corps = json.loads(req.data)
        chemin = req.full_url.rsplit("/", 1)[-1]
        self.appels.append((chemin, dict(req.header_items()), corps))
        if chemin == "login":
            if self.refuser_login:
                raise HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))
            return Reponse({"status": "OK"}, {"Authorization": "Bearer jwt-simule"})
        attendu = ("listdevices", None) if self.manager else ("devices", "list")
        if (chemin, corps.get("operation")) != attendu:
            raise HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        opts = corps["options"]
        inconnues = [c for c in opts["specific_columns"] if c in self.inconnues]
        if inconnues:
            return Reponse({"status": "OK", "response": [{"status": "UNKNOWN_COLUMNS", "unknown_columns": inconnues}]})
        lot_complet = self.par_os.get(opts["os"], [])
        taille, page = opts["page_size"], opts["page"]
        lot = lot_complet[(page - 1) * taille: page * taille]
        if not lot:
            bloc = {"status": "DEVICES_NOTFOUND"}
        else:
            bloc = {"status": "OK", "devices": lot, "rows": str(len(lot_complet)), "page_size": taille, "page": page}
        return Reponse({"status": "OK", "response": [bloc] if self.forme_liste else bloc})


def champ(id_, label, valeur, type_="CONCEALED", **autres):
    return {"id": id_, "label": label, "value": valeur, "type": type_, **autres}


def faux_connect(coffres):
    """1Password Connect simulé : {nom du coffre: {titre de l'élément: [champs]}}."""
    noms = list(coffres)

    def api_(chemin):
        morceaux = chemin.split("?")[0].strip("/").split("/")[2:]
        if not morceaux:
            return [{"id": str(i), "name": n} for i, n in enumerate(noms)]
        elements = coffres[noms[int(morceaux[0])]]
        titres = list(elements)
        if len(morceaux) == 2:
            return [{"id": str(i), "title": t} for i, t in enumerate(titres)]
        return {"fields": elements[titres[int(morceaux[2])]]}
    return api_


class ApiTests(TestCase):
    def test_connexion_puis_jwt_et_jeton_dans_chaque_appel(self):
        faux = FauxMosyle({"mac": [appareil("1", "Mac de Julien")]})
        with mock.patch.object(api, "urlopen", faux):
            appareils = api.ClientMosyle(IDS).appareils("mac")
        self.assertEqual([a["device_name"] for a in appareils], ["Mac de Julien"])
        login, entetes_login, corps_login = faux.appels[0]
        self.assertEqual(login, "login")
        self.assertEqual(corps_login["email"], "admin@exemple.example")
        self.assertEqual(entetes_login["Accesstoken"], "jeton-test")
        chemin, entetes, corps = faux.appels[1]
        self.assertEqual((chemin, corps["operation"]), ("devices", "list"))
        self.assertEqual(entetes["Authorization"], "Bearer jwt-simule")
        self.assertEqual(entetes["Accesstoken"], "jeton-test")
        self.assertNotIn("accessToken", corps)
        self.assertEqual(corps["options"]["os"], "mac")

    def test_pagination_et_reponse_sous_forme_d_objet(self):
        macs = [appareil(str(i), f"Mac {i}") for i in range(450)]
        faux = FauxMosyle({"mac": macs}, forme_liste=False)
        with mock.patch.object(api, "urlopen", faux):
            client = api.ClientMosyle(IDS)
            self.assertEqual(len(client.appareils("mac")), 450)
            self.assertEqual(client.appareils("ios"), [])
        self.assertEqual([c[0] for c in faux.appels].count("login"), 1, "le JWT est réutilisé")
        self.assertEqual([c[2]["options"]["page"] for c in faux.appels if c[0] == "devices"], [1, 2, 3, 1])

    def test_mosyle_manager(self):
        ids = replace(IDS, url="https://managerapi.mosyle.com/v2")
        faux = FauxMosyle({"mac": [appareil("1", "Mac du lycée")]}, manager=True)
        with mock.patch.object(api, "urlopen", faux):
            self.assertEqual(len(api.ClientMosyle(ids).appareils("mac")), 1)
        self.assertEqual([c[0] for c in faux.appels], ["login", "listdevices"])
        self.assertTrue(all(c[2]["accessToken"] == "jeton-test" for c in faux.appels))

    def test_colonne_inconnue_retiree(self):
        faux = FauxMosyle({"mac": [appareil("1", "Mac")], "ios": [appareil("2", "iPhone")]}, inconnues=["battery"])
        with mock.patch.object(api, "urlopen", faux):
            client = api.ClientMosyle(IDS)
            self.assertEqual(len(client.appareils("mac")) + len(client.appareils("ios")), 2)
        listes = [c for c in faux.appels if c[0] == "devices"]
        self.assertEqual(len(listes), 3, "la colonne refusée n'est plus redemandée")
        self.assertNotIn("battery", listes[-1][2]["options"]["specific_columns"])

    def test_identifiants_refuses(self):
        with mock.patch.object(api, "urlopen", FauxMosyle(refuser_login=True)):
            ok, message = api.ClientMosyle(IDS).tester()
        self.assertFalse(ok)
        self.assertIn("refusé", message)

    def test_erreur_par_element(self):
        def repond(req, timeout=None):
            if req.full_url.endswith("login"):
                return Reponse({}, {"Authorization": "jwt"})
            return Reponse({"status": "OK", "elements": [{"status": "INVALID_DATA", "info": "Invalid type of data: os"}]})
        with mock.patch.object(api, "urlopen", repond):
            with self.assertRaisesMessage(api.ErreurMosyle, "Invalid type of data: os"):
                api.ClientMosyle(IDS).appareils("mac")

    def test_identifiants_incomplets(self):
        with self.assertRaises(api.ErreurMosyle):
            api.ClientMosyle(api.Identifiants("", "a@b.c", "x"))


@mock.patch.dict(os.environ, SECRETS)
class SynchroTests(TestCase):
    def setUp(self):
        activer()
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        self.garage = Client.objects.create(nom="Garage Martin", statut="client")
        self.l_ferme = LienMosyle.objects.create(client=self.ferme)  # étiquette = code client
        self.l_garage = LienMosyle.objects.create(client=self.garage, etiquette="garage-martin")

    def faux(self):
        return FauxMosyle({
            "mac": [appareil("A", "Mac bureau", tags=f"{self.ferme.code_client}, compta"),
                    appareil("B", "Mac atelier", tags="Garage-Martin")],
            "ios": [appareil("C", "iPhone Julien", tags=[self.ferme.code_client], os_="ios", model_name="iPhone 15")],
        })

    def lancer(self, client=None):
        c = connecteur("mosyle")
        c.limiter_a = client
        return lancer(c, "appareils")

    def test_repartition_par_etiquette_et_journal(self):
        with mock.patch.object(api, "urlopen", self.faux()):
            journal = self.lancer()
        self.assertEqual(journal.statut, "ok", journal.message)
        self.assertEqual(journal.crees, 3)
        self.assertEqual(sorted(self.ferme.appareils_mosyle.values_list("nom", flat=True)), ["Mac bureau", "iPhone Julien"])
        self.assertEqual(list(self.garage.appareils_mosyle.values_list("nom", flat=True)), ["Mac atelier"])
        mac = AppareilMosyle.objects.get(udid="A")
        self.assertEqual((mac.version_systeme, mac.batterie, str(mac.disque_libre_go)), ("15.2", 87, "120.5"))
        self.assertTrue(mac.supervise)
        self.assertIsNotNone(mac.dernier_contact)
        self.l_ferme.refresh_from_db()
        self.assertFalse(self.l_ferme.en_erreur)
        self.assertIn("2 appareils", self.l_ferme.dernier_resultat)
        with mock.patch.object(api, "urlopen", self.faux()):
            journal = self.lancer()
        self.assertEqual((journal.crees, journal.mis_a_jour), (0, 3))

    def test_appareil_disparu_retire(self):
        AppareilMosyle.objects.create(client=self.ferme, udid="ANCIEN", nom="Vieux Mac")
        with mock.patch.object(api, "urlopen", self.faux()):
            self.lancer(self.ferme)
        self.assertFalse(AppareilMosyle.objects.filter(udid="ANCIEN").exists())
        self.assertFalse(self.garage.appareils_mosyle.exists(), "limité au client demandé")

    def test_echec_note_sur_le_lien_sans_effacer(self):
        AppareilMosyle.objects.create(client=self.ferme, udid="A", nom="Mac bureau")
        with mock.patch.object(api, "urlopen", FauxMosyle(refuser_login=True)):
            journal = self.lancer()
        self.assertEqual(journal.statut, "partiel")
        self.assertEqual(journal.erreurs, 2)
        self.l_ferme.refresh_from_db()
        self.assertTrue(self.l_ferme.en_erreur)
        self.assertTrue(AppareilMosyle.objects.filter(udid="A").exists(), "un échec ne vide pas la fiche")

    def test_tester_la_connexion(self):
        with mock.patch.object(api, "urlopen", self.faux()):
            ok, message = tester(connecteur("mosyle"))
        self.assertTrue(ok, message)
        self.assertIn("2 Mac", message)

    @mock.patch.dict(os.environ, {"INTEGRATION_MOSYLE_JETON": "", "INTEGRATION_MOSYLE_MOT_DE_PASSE": ""})
    def test_sans_compte_societe(self):
        Integration.objects.filter(code="mosyle").update(reglages={})
        ok, message = tester(connecteur("mosyle"))
        self.assertFalse(ok)
        self.assertIn("1Password n'est pas branché", message)

    @override_settings(ONEPASSWORD_CONNECT_URL="http://op.example", ONEPASSWORD_CONNECT_JETON="op")
    def test_compte_dedie_lu_dans_1password(self):
        self.l_garage.mode = LienMosyle.Mode.DEDIE
        self.l_garage.save()
        coffre = f"{self.garage.code_client} - {self.garage.nom}"
        contenu = {coffre: {"Mosyle API": [
            champ("a1", "accessToken", "jeton-garage"), champ("username", "username", "it@garage.example", "STRING"),
            champ("password", "password", "mdp-garage", purpose="PASSWORD")]}}
        faux = FauxMosyle({"mac": [appareil("Z", "Mac du garage")]})
        with mock.patch("documentation.onepassword._api", faux_connect(contenu)), mock.patch.object(api, "urlopen", faux):
            self.lancer(self.garage)
        self.assertEqual(list(self.garage.appareils_mosyle.values_list("nom", flat=True)), ["Mac du garage"])
        self.assertEqual(faux.appels[0][1]["Accesstoken"], "jeton-garage")
        self.assertEqual(faux.appels[0][2]["email"], "it@garage.example")

    @override_settings(ONEPASSWORD_CONNECT_URL="", ONEPASSWORD_CONNECT_JETON="")
    def test_compte_dedie_sans_1password(self):
        self.l_garage.mode = LienMosyle.Mode.DEDIE
        self.l_garage.save()
        self.lancer(self.garage)
        self.l_garage.refresh_from_db()
        self.assertTrue(self.l_garage.en_erreur)
        self.assertIn("1Password", self.l_garage.dernier_resultat)

    def test_onepassword_champs(self):
        from documentation import onepassword
        reponses = {
            "/v1/vaults?filter=": [{"id": "v1"}],
            "/v1/vaults/v1/items?filter=": [{"id": "e1"}],
            "/v1/vaults/v1/items/e1": {"fields": [
                {"label": "accessToken", "value": "jt"},
                {"label": "username", "purpose": "USERNAME", "value": "it@x.example"},
                {"label": "mot de passe", "purpose": "PASSWORD", "value": "pw"}]},
        }
        def api_(chemin):
            return next(v for k, v in reponses.items() if chemin.startswith(k))
        with mock.patch.object(onepassword, "_api", api_):
            c = onepassword.champs("Client X", "Mosyle API")
        self.assertEqual((c["accesstoken"], c["username"], c["password"]), ("jt", "it@x.example", "pw"))


@mock.patch.dict(os.environ, SECRETS)
class EcranTests(TestCase):
    def setUp(self):
        activer()
        self.camille = User.objects.create_user("camille", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(self.camille)  # module Support
        self.client.force_login(self.camille)
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")

    def test_fiche_propose_de_relier(self):
        r = self.client.get(f"/clients/{self.ferme.pk}/infrastructure/")
        self.assertContains(r, "Appareils Apple")
        self.assertContains(r, "Relier à Mosyle")

    def test_relier_synchronise_et_affiche(self):
        faux = FauxMosyle({"mac": [appareil("A", "Mac bureau", tags=self.ferme.code_client)]})
        with mock.patch.object(api, "urlopen", faux):
            r = self.client.post(f"/integrations/mosyle/clients/{self.ferme.pk}/lien/",
                                 {"mode": "etiquette", "etiquette": "", "element_1password": "Mosyle API"}, follow=True)
        self.assertContains(r, "Mac bureau")
        self.assertContains(r, "1 appareil")
        self.assertNotContains(r, "mdp-test")
        self.assertNotContains(r, "jeton-test")

    def test_retirer_le_lien(self):
        LienMosyle.objects.create(client=self.ferme)
        AppareilMosyle.objects.create(client=self.ferme, udid="A", nom="Mac bureau")
        self.client.post(f"/integrations/mosyle/clients/{self.ferme.pk}/lien/", {"retirer": "1"})
        self.assertFalse(LienMosyle.objects.exists())
        self.assertFalse(AppareilMosyle.objects.exists())

    def test_reserve_au_module_support(self):
        autre = User.objects.create_user("commercial", password="x", is_staff=True)
        self.client.force_login(autre)
        self.assertNotContains(self.client.get(f"/clients/{self.ferme.pk}/infrastructure/"), "Appareils Apple")
        r = self.client.post(f"/integrations/mosyle/clients/{self.ferme.pk}/lien/", {"mode": "etiquette"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(LienMosyle.objects.exists())

    def test_connecteur_desactive(self):
        Integration.objects.filter(code="mosyle").update(active=False)
        self.assertNotContains(self.client.get(f"/clients/{self.ferme.pk}/infrastructure/"), "Appareils Apple")
        r = self.client.post(f"/integrations/mosyle/clients/{self.ferme.pk}/lien/", {"mode": "etiquette"})
        self.assertEqual(r.status_code, 404)
