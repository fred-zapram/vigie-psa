"""Connecteur Datto RMM, avec des réponses de l'API simulées (aucun appel réseau)."""
import io
import json
import os
import urllib.error
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from clients.models import Client
from integrations.models import Integration, JournalSynchro, LienExterne
from integrations.registre import classe
from integrations_datto import synchro
from integrations_datto.api import AccesRefuse, ClientDatto, ErreurDatto, horodatage
from integrations_datto.rattachement import client_par_code
from integrations_datto.models import AlerteDatto, AppareilDatto
from support.models import Priorite, Ticket

User = get_user_model()
SECRETS = {"INTEGRATION_DATTO_CLE": "cle-test", "INTEGRATION_DATTO_SECRET": "secret-test"}
MS = 1764583200000  # 1/12/2025 10:00 UTC, en millisecondes


def site(uid, nom, description="", n=2):
    return {"uid": uid, "name": nom, "description": description, "portalUrl": f"https://merlot.rmm.datto.com/site/{uid}",
            "devicesStatus": {"numberOfDevices": n, "numberOfOnlineDevices": n - 1, "numberOfOfflineDevices": 1}}


def appareil(uid, nom, site_uid, en_ligne=True, av="RunningAndUpToDate", correctifs="FullyPatched", supprime=False):
    return {"uid": uid, "hostname": nom, "siteUid": site_uid, "online": en_ligne, "deleted": supprime,
            "deviceType": {"category": "Desktop", "type": "Desktop"}, "operatingSystem": "Windows 11 Pro",
            "lastLoggedInUser": "PME\\sophie", "lastSeen": MS, "intIpAddress": "192.168.1.20",
            "extIpAddress": "203.0.113.4", "antivirus": {"antivirusProduct": "Defender", "antivirusStatus": av},
            "patchManagement": {"patchStatus": correctifs}, "rebootRequired": False,
            "portalUrl": f"https://merlot.rmm.datto.com/device/{uid}", "webRemoteUrl": ""}


def alerte(uid, site_uid, appareil_uid, nom_appareil, priorite="High", classe_ctx="perf_disk_usage_ctx",
           diagnostic="Disque C: plein à 95 %", muted=False):
    return {"alertUid": uid, "priority": priorite, "diagnostics": diagnostic, "resolved": False, "muted": muted,
            "timestamp": MS, "alertContext": {"@class": classe_ctx, "diskName": "C:"},
            "alertSourceInfo": {"deviceUid": appareil_uid, "deviceName": nom_appareil, "siteUid": site_uid,
                                "siteName": "Site " + site_uid}}


class FausseAPI:
    """Remplace ClientDatto dans les synchros."""

    def __init__(self, sites=(), appareils=None, alertes=()):
        self._sites, self._appareils, self._alertes = list(sites), appareils or {}, list(alertes)
        self.resolues = []

    def sites(self):
        return self._sites

    def appareils_du_site(self, uid):
        return self._appareils.get(uid, [])

    def alertes_ouvertes(self):
        return self._alertes

    def resoudre_alerte(self, uid):
        self.resolues.append(uid)
        return {}


class Base(TestCase):
    def setUp(self):
        self.integration = Integration.objects.create(code="datto", active=True, reglages={"plateforme": "merlot"})
        self.connecteur = classe("datto")(self.integration)
        self.c = Client.objects.create(nom="Menuiserie Duval", statut="client")

    def journal(self, action):
        return JournalSynchro(integration=self.integration, action=action)

    def regler(self, **valeurs):
        self.integration.reglages.update(valeurs)
        self.integration.save()

    def parc(self, api):
        return synchro.synchroniser_parc(api, self.connecteur, self.journal("parc"))

    def alertes(self, api):
        return synchro.synchroniser_alertes(api, self.connecteur, self.journal("alertes"))


class Declaration(Base):
    def test_connecteur_enregistre(self):
        c = self.connecteur
        self.assertEqual((c.nom, c.module, c.categorie), ("Datto RMM", "support", "Supervision"))
        self.assertEqual([s.code for s in c.synchros], ["alertes", "parc"])
        self.assertEqual(c.variable_secret(c.secrets[0]), "INTEGRATION_DATTO_CLE")
        self.assertEqual(c.fichier_coffre(c.secrets[1]), "psa-datto-secret.txt")
        self.assertTrue(c.reglage("creer_tickets"))
        self.assertEqual(c.reglage("priorite_minimale"), "Moderate")

    def test_secrets_manquants(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for v in SECRETS:
                os.environ.pop(v, None)
            self.assertEqual(len(self.connecteur.manquants()), 2)
        with mock.patch.dict(os.environ, SECRETS):
            self.assertEqual(self.connecteur.manquants(), [])

    def test_horodatage(self):
        self.assertEqual(horodatage(MS).year, 2025)
        self.assertEqual(horodatage("2026-12-01T10:00:00Z").hour, 10)
        self.assertIsNone(horodatage(None))
        self.assertIsNone(horodatage("n'importe quoi"))


class Reponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ClientAPI(TestCase):
    def ouvrir(self, *reponses):
        self.demandes = []
        file = list(reponses)

        def ouvrir(req, timeout=None):
            self.demandes.append(req)
            r = file.pop(0)
            if isinstance(r, int):
                raise urllib.error.HTTPError(req.full_url, r, "err", {}, io.BytesIO(b""))
            return Reponse(json.dumps(r).encode())
        return ClientDatto("merlot", "cle", "secret", ouvrir=ouvrir, dormir=lambda s: None)

    def test_jeton_puis_pagination(self):
        jeton = {"access_token": "J1", "expires_in": 360000}
        page1 = {"pageDetails": {"nextPageUrl": "https://merlot-api.centrastage.net/api/v2/account/sites?page=1&max=250"},
                 "sites": [site("s1", "A")]}
        page2 = {"pageDetails": {"nextPageUrl": None}, "sites": [site("s2", "B")]}
        api = self.ouvrir(jeton, page1, page2)
        self.assertEqual([s["uid"] for s in api.sites()], ["s1", "s2"])
        auth = self.demandes[0]
        self.assertEqual(auth.full_url, "https://merlot-api.centrastage.net/auth/oauth/token")
        self.assertIn(b"grant_type=password", auth.data)
        self.assertTrue(auth.get_header("Authorization").startswith("Basic "))
        self.assertEqual(self.demandes[1].get_header("Authorization"), "Bearer J1")
        self.assertIn("max=250", self.demandes[1].full_url)
        self.assertEqual(len(self.demandes), 3)  # un seul jeton pour les deux pages

    def test_mauvaise_cle(self):
        api = self.ouvrir(400)
        with self.assertRaises(AccesRefuse):
            api.compte()

    def test_jeton_expire_redemande(self):
        api = self.ouvrir({"access_token": "J1"}, 401, {"access_token": "J2"}, {"name": "Exemple"})
        self.assertEqual(api.compte()["name"], "Exemple")
        self.assertEqual(self.demandes[-1].get_header("Authorization"), "Bearer J2")

    def test_trop_de_requetes(self):
        api = self.ouvrir({"access_token": "J1"}, 429, {"name": "Exemple"})
        self.assertEqual(api.compte()["name"], "Exemple")
        api = self.ouvrir({"access_token": "J1"}, 429, 429)
        with self.assertRaises(ErreurDatto):
            api.compte()

    def test_pagination_hors_plateforme_refusee(self):
        api = self.ouvrir({"access_token": "J1"},
                          {"pageDetails": {"nextPageUrl": "https://ailleurs.example/x"}, "alerts": []})
        with self.assertRaises(ErreurDatto):
            api.alertes_ouvertes()

    def test_plateforme_inconnue(self):
        with self.assertRaises(ErreurDatto):
            ClientDatto("bordeaux", "c", "s")

    def test_tester_connexion(self):
        with mock.patch.dict(os.environ, SECRETS), \
                mock.patch.object(ClientDatto, "compte", return_value={"name": "Exemple", "devicesStatus": {"numberOfDevices": 12}}):
            c = classe("datto")(Integration.objects.create(code="datto", active=True))
            self.assertIn("Exemple", c.tester_connexion())
            self.assertIn("12 appareil", c.tester_connexion())


class Parc(Base):
    def test_sites_appareils_et_rattachement_par_code(self):
        api = FausseAPI(sites=[site("s1", f"Duval {self.c.code_client}"), site("s2", "Interne Exemple")],
                        appareils={"s1": [appareil("d1", "DUVAL-PC1", "s1"),
                                          appareil("d2", "DUVAL-SRV", "s1", en_ligne=False, av="NotRunning"),
                                          appareil("d3", "ANCIEN", "s1", supprime=True)]})
        j = self.parc(api)
        s1 = LienExterne.objects.get(integration="datto", genre="site", id_externe="s1")
        self.assertEqual(s1.client, self.c)
        self.assertIsNone(LienExterne.objects.get(id_externe="s2").client)
        self.assertEqual(AppareilDatto.objects.count(), 2)
        srv = AppareilDatto.objects.get(uid="d2")
        self.assertEqual(srv.antivirus_affiche, ("alerte", "Arrêté"))
        self.assertEqual(srv.systeme, "Windows 11 Pro")
        self.assertEqual(j.crees, 4)  # 2 sites, 2 appareils

        # Deuxième passage : un appareil a disparu, rien n'est recréé.
        api._appareils["s1"] = [appareil("d1", "DUVAL-PC1", "s1")]
        j = self.parc(api)
        self.assertEqual(list(AppareilDatto.objects.values_list("uid", flat=True)), ["d1"])
        self.assertEqual(j.crees, 0)

    def test_rattachement_manuel_respecte(self):
        autre = Client.objects.create(nom="Autre", statut="client")
        LienExterne.objects.create(integration="datto", genre="site", id_externe="s1", client=autre,
                                   donnees={"manuel": True})
        self.parc(FausseAPI(sites=[site("s1", f"Duval {self.c.code_client}")]))
        self.assertEqual(LienExterne.objects.get(id_externe="s1").client, autre)

    def test_site_disparu_garde_le_lien(self):
        self.parc(FausseAPI(sites=[site("s1", self.c.code_client)], appareils={"s1": [appareil("d1", "PC", "s1")]}))
        self.parc(FausseAPI(sites=[]))
        self.assertEqual(LienExterne.objects.get(id_externe="s1").client, self.c)
        self.assertFalse(AppareilDatto.objects.exists())


class Rattachement(Base):
    def lien(self, uid="s1"):
        return LienExterne.objects.get(integration="datto", genre="site", id_externe=uid)

    def test_code_client_colle_ou_mal_separe(self):
        code = self.c.code_client
        for nom in (f"DUVAL_{code}", f"{code}_Siege", code.replace("-", " "), code.replace("-", "\u2013"), code.lower()):
            self.assertEqual(client_par_code(nom), self.c, nom)
        self.assertIsNone(client_par_code(code + "9"))
        self.assertIsNone(client_par_code("X" + code))

    def test_ancien_numero_du_client(self):
        """Client repris de Dolibarr avec un code à cinq chiffres : c'est lui qui est écrit dans Datto."""
        Client.objects.filter(pk=self.c.pk).update(reference_externe="CU2305-00012")
        Client.objects.create(nom="Autre", statut="client", reference_externe="38500")
        self.assertEqual(client_par_code("Duval (CU2305-00012)"), self.c)
        self.assertIsNone(client_par_code("Duval CU2305-000123"))
        self.assertIsNone(client_par_code("1 place de la Gare 38500 Exempleville"))

    def test_nom_identique_et_homonymes(self):
        self.parc(FausseAPI(sites=[site("s1", "S.A.R.L. MENUISERIE DUVAL"), site("s2", "Duval")]))
        self.assertEqual(self.lien().client, self.c)
        self.assertIsNone(self.lien("s2").client)
        LienExterne.objects.all().delete()
        Client.objects.create(nom="Menuiserie Duval SAS", statut="client")
        j = self.parc(FausseAPI(sites=[site("s1", "Menuiserie Duval")]))
        self.assertIsNone(self.lien().client)
        self.assertIn("1 site(s) sans client", j.details[-1]["texte"])

    def test_nom_reglable_et_ne_remplace_pas_un_rattachement(self):
        self.regler(associer_par_nom=False)
        self.parc(FausseAPI(sites=[site("s1", "Menuiserie Duval")]))
        self.assertIsNone(self.lien().client)
        self.regler(associer_par_nom=True)
        autre = Client.objects.create(nom="Autre", statut="client")
        LienExterne.objects.update(client=autre)
        self.parc(FausseAPI(sites=[site("s1", "Menuiserie Duval")]))
        self.assertEqual(self.lien().client, autre)

    def test_site_vu_d_abord_par_une_alerte(self):
        api = FausseAPI(alertes=[alerte("a1", "s1", "d1", "PC1")])
        api._alertes[0]["alertSourceInfo"]["siteName"] = "Menuiserie Duval"
        self.alertes(api)
        self.assertEqual(Ticket.objects.get().client, self.c)

    def test_meme_nom_d_appareil_chez_deux_clients(self):
        autre = Client.objects.create(nom="Cabinet Morel", statut="client")
        self.parc(FausseAPI(sites=[site("s1", "Menuiserie Duval"), site("s2", "Cabinet Morel")]))
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "PC-ACCUEIL"), alerte("a2", "s2", "d2", "PC-ACCUEIL")]))
        self.assertEqual(AlerteDatto.objects.get(uid="a1").ticket.client, self.c)
        self.assertEqual(AlerteDatto.objects.get(uid="a2").ticket.client, autre)

    def test_tickets_ouverts_sans_client_repris(self):
        self.regler(tickets_sans_client=True)
        self.parc(FausseAPI(sites=[site("s1", "Site inconnu")]))
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "PC1")]))
        self.assertIsNone(Ticket.objects.get().client)
        self.parc(FausseAPI(sites=[site("s1", "Site inconnu", self.c.code_client)]))
        t = Ticket.objects.get()
        self.assertEqual(t.client, self.c)
        self.assertTrue(t.messages.filter(texte__contains="Menuiserie Duval").exists())


class Alertes(Base):
    def setUp(self):
        super().setUp()
        self.parc(FausseAPI(sites=[site("s1", self.c.code_client), site("s2", "Sans client")],
                            appareils={"s1": [appareil("d1", "DUVAL-PC1", "s1")]}))

    def test_alerte_ouvre_un_ticket(self):
        j = self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1", priorite="Critical")]))
        a = AlerteDatto.objects.get(uid="a1")
        t = a.ticket
        self.assertEqual(t.client, self.c)
        self.assertEqual(t.priorite, Priorite.URGENTE)
        self.assertEqual(t.canal, Ticket.Canal.INTERNE)
        self.assertEqual(t.sujet, "DUVAL-PC1 : Disque C: plein à 95 %")
        self.assertIn("Datto RMM", t.liste_etiquettes)
        self.assertIn("https://merlot.rmm.datto.com/device/d1", t.description)
        self.assertEqual(a.appareil.uid, "d1")
        self.assertEqual(a.libelle_nature, "Espace disque")
        self.assertEqual(j.crees, 1)
        # Repasser ne crée ni alerte ni ticket de plus.
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1", priorite="Critical")]))
        self.assertEqual(Ticket.objects.count(), 1)

    def test_seuil_sourdine_et_reglages(self):
        self.alertes(FausseAPI(alertes=[
            alerte("bas", "s1", "d1", "DUVAL-PC1", priorite="Low"),
            alerte("muet", "s1", "d1", "DUVAL-PC1", priorite="High", classe_ctx="ping_ctx", muted=True),
            alerte("orphelin", "s2", "", "PC-INCONNU", priorite="High"),
        ]))
        self.assertEqual(AlerteDatto.objects.count(), 3)
        self.assertFalse(Ticket.objects.exists())
        self.regler(priorite_minimale="Low", tickets_sans_client=True)
        self.alertes(FausseAPI(alertes=[alerte("bas", "s1", "d1", "DUVAL-PC1", priorite="Low"),
                                        alerte("orphelin", "s2", "", "PC-INCONNU", priorite="High")]))
        self.assertEqual(Ticket.objects.count(), 2)
        self.assertIsNone(AlerteDatto.objects.get(uid="orphelin").ticket.client)
        self.regler(creer_tickets=False)
        self.alertes(FausseAPI(alertes=[alerte("x", "s1", "d1", "DUVAL-PC1", priorite="Critical")]))
        self.assertEqual(Ticket.objects.count(), 2)

    def test_meme_panne_meme_ticket(self):
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1", classe_ctx="online_offline_status_ctx",
                                               diagnostic="Hors ligne")]))
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1", classe_ctx="online_offline_status_ctx"),
                                        alerte("a2", "s1", "d1", "DUVAL-PC1", classe_ctx="online_offline_status_ctx",
                                               diagnostic="Toujours hors ligne")]))
        self.assertEqual(Ticket.objects.count(), 1)
        t = Ticket.objects.get()
        self.assertEqual(AlerteDatto.objects.get(uid="a2").ticket, t)
        self.assertTrue(t.messages.filter(texte__contains="Toujours hors ligne").exists())

    def test_alerte_disparue_resout_le_ticket_non_traite(self):
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")]))
        t = Ticket.objects.get()
        self.alertes(FausseAPI(alertes=[]))
        t.refresh_from_db()
        self.assertEqual(t.statut, Ticket.Statut.RESOLU)
        self.assertIsNotNone(AlerteDatto.objects.get(uid="a1").resolue_le)
        self.assertTrue(t.messages.filter(texte__startswith="Alerte résolue dans Datto RMM").exists())

    def test_alerte_disparue_ticket_en_cours_reste_ouvert(self):
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")]))
        t = Ticket.objects.get()
        t.statut = Ticket.Statut.OUVERT
        t.save()
        self.alertes(FausseAPI(alertes=[]))
        t.refresh_from_db()
        self.assertEqual(t.statut, Ticket.Statut.OUVERT)
        self.assertTrue(t.messages.filter(texte__startswith="Alerte résolue dans Datto RMM").exists())

    def test_ticket_resolu_resout_l_alerte_dans_datto(self):
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")]))
        t = Ticket.objects.get()
        t.statut = Ticket.Statut.RESOLU
        t.save()
        api = FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")])
        self.alertes(api)
        self.assertEqual(api.resolues, [])  # option désactivée par défaut
        self.regler(resoudre_alertes=True)
        self.alertes(api)
        self.assertEqual(api.resolues, ["a1"])
        self.assertIsNotNone(AlerteDatto.objects.get(uid="a1").resolue_le)

    def test_synchro_par_le_socle(self):
        from integrations.execution import lancer
        with mock.patch.dict(os.environ, SECRETS), \
                mock.patch("integrations_datto.connecteur.ClientDatto",
                           return_value=FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")])):
            j = lancer(self.connecteur, "alertes")
        self.assertEqual(j.statut, "ok", j.message)
        self.assertEqual(Ticket.objects.count(), 1)


class Ecrans(Base):
    def setUp(self):
        super().setUp()
        self.camille = User.objects.create_user("camille", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(self.camille)
        self.parc(FausseAPI(sites=[site("s1", self.c.code_client), site("s2", "Sans client")],
                            appareils={"s1": [appareil("d1", "DUVAL-PC1", "s1", av="NotRunning")]}))
        self.alertes(FausseAPI(alertes=[alerte("a1", "s1", "d1", "DUVAL-PC1")]))

    def test_panneau_sur_la_fiche_client(self):
        r = self.client.get(f"/clients/{self.c.pk}/infrastructure/")
        self.assertContains(r, "Parc supervisé")
        self.assertContains(r, "DUVAL-PC1")
        self.assertContains(r, "Arrêté")
        self.assertContains(r, Ticket.objects.get().reference)

    def test_panneau_masque_sans_site(self):
        autre = Client.objects.create(nom="Sans Datto", statut="client")
        self.assertNotContains(self.client.get(f"/clients/{autre.pk}/infrastructure/"), "Parc supervisé")

    def test_panneau_masque_si_desactive(self):
        Integration.objects.filter(code="datto").update(active=False)
        self.assertNotContains(self.client.get(f"/clients/{self.c.pk}/infrastructure/"), "Parc supervisé")

    def test_pages_et_rattachement(self):
        self.assertContains(self.client.get("/integrations/datto/sites/"), "Sans client")
        self.assertContains(self.client.get("/integrations/datto/sites/?vue=a_rattacher"), "Sans client")
        self.assertContains(self.client.get("/integrations/datto/alertes/"), "DUVAL-PC1")
        self.assertEqual(self.client.get("/integrations/datto/alertes/?vue=resolues").status_code, 200)
        s2 = LienExterne.objects.get(id_externe="s2")
        r = self.client.post(f"/integrations/datto/sites/{s2.pk}/client/", {"client": self.c.pk, "vue": "a_rattacher"})
        self.assertRedirects(r, "/integrations/datto/sites/?vue=a_rattacher")
        s2.refresh_from_db()
        self.assertEqual(s2.client, self.c)
        self.assertTrue(s2.donnees["manuel"])
        self.client.post(f"/integrations/datto/sites/{s2.pk}/client/", {"client": ""})
        s2.refresh_from_db()
        self.assertIsNone(s2.client)

    def rattacher(self, uid, **valeurs):
        lien = LienExterne.objects.get(id_externe=uid)
        r = self.client.post(f"/integrations/datto/sites/{lien.pk}/client/", valeurs, follow=True)
        self.assertEqual(r.status_code, 200)
        lien.refresh_from_db()
        return lien

    def test_enregistrer_sans_choix_ne_bloque_pas_l_automatique(self):
        self.assertNotIn("manuel", self.rattacher("s2", client="").donnees)
        self.parc(FausseAPI(sites=[site("s2", "Sans client", self.c.code_client)]))
        self.assertEqual(LienExterne.objects.get(id_externe="s2").client, self.c)

    def test_remettre_en_automatique(self):
        lien = self.rattacher("s1", client="")
        self.assertTrue(lien.donnees["manuel"])
        self.assertContains(self.client.get("/integrations/datto/sites/"), "Remettre en automatique")
        lien = self.rattacher("s1", auto="1")
        self.assertEqual(lien.client, self.c)
        self.assertNotIn("manuel", lien.donnees)

    def test_rattacher_met_a_jour_le_parc_et_les_tickets(self):
        from parc.models import Appareil
        autre = Client.objects.create(nom="Cabinet Morel", statut="client")
        self.assertEqual(Ticket.objects.get().client, self.c)
        self.rattacher("s1", client=self.c.pk)
        self.assertEqual(Appareil.objects.get(retire_le__isnull=True).client, self.c)
        self.rattacher("s1", client=autre.pk)
        self.assertEqual(Appareil.objects.get(retire_le__isnull=True).client, autre)
        self.assertEqual(Ticket.objects.get().client, autre)  # personne n'y avait touché

    def test_ticket_deja_pris_en_charge_garde_son_client(self):
        autre = Client.objects.create(nom="Cabinet Morel", statut="client")
        Ticket.objects.update(statut=Ticket.Statut.OUVERT)
        self.rattacher("s1", client=autre.pk)
        self.assertEqual(Ticket.objects.get().client, self.c)

    def test_suspect_deja_rattache_reste_choisi(self):
        suspect = Client.objects.create(nom="Futur Client", statut="suspect")
        self.assertNotContains(self.client.get("/integrations/datto/sites/"), "Futur Client")
        LienExterne.objects.filter(id_externe="s2").update(client=suspect)
        self.assertContains(self.client.get("/integrations/datto/sites/"), f'value="{suspect.pk}" selected')

    def test_pages_fermees_si_desactive(self):
        Integration.objects.filter(code="datto").update(active=False)
        u = User.objects.create_user("jp", password="x", is_staff=True)
        self.client.force_login(u)
        self.assertEqual(self.client.get("/integrations/datto/sites/").status_code, 404)
