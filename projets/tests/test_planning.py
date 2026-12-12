"""Équipe des projets, numéros PRJAAMMXXX, planning des ressources et agendas d'entreprise."""
import importlib
from datetime import date, time, timedelta
from unittest import mock

from django.apps import apps
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from clients.models import Client
from projets import agenda
from projets.forms import TacheRapideForm
from projets.models import AgendaPlanning, EvenementAgenda, Projet, Tache
from projets.planning import planning

NEXTCLOUD = {"NEXTCLOUD_URL": "https://cloud.exemple.fr", "NEXTCLOUD_UTILISATEUR": "psa",
             "NEXTCLOUD_MOT_DE_PASSE": "x", "SUPPORT_CRM_URL": "https://psa.exemple.fr"}


def personne(login, prenom, nom, **kw):
    # Comme avec le fournisseur d'identité : l'identifiant est une clé opaque, le nom est à part.
    return User.objects.create_user(login, password="x", is_staff=True, first_name=prenom, last_name=nom, **kw)


class NumerosTests(TestCase):
    def test_compteur_global_qui_ne_repart_pas_a_zero(self):
        client = Client.objects.create(nom="Cabinet Martin")
        aamm = timezone.localdate().strftime("%y%m")
        Projet.objects.create(nom="Ancien", client=client, numero="PRJ2601041")
        self.assertEqual(Projet.objects.create(nom="Nouveau", client=client).numero, f"PRJ{aamm}042")

    def test_migration_renomme_les_anciens_numeros(self):
        client = Client.objects.create(nom="Cabinet Martin")
        a = Projet.objects.create(nom="A", client=client, numero="PRJ2026-001")
        b = Projet.objects.create(nom="B", client=client, numero="PRJ2026-002")
        Projet.objects.filter(pk=a.pk).update(cree_le=timezone.make_aware(timezone.datetime(2026, 11, 30, 12)))
        Projet.objects.filter(pk=b.pk).update(cree_le=timezone.make_aware(timezone.datetime(2026, 12, 2, 12)))
        migration = importlib.import_module("projets.migrations.0004_numeros_projets_existants")
        migration.renommer(apps, None)
        a.refresh_from_db(), b.refresh_from_db()
        self.assertEqual((a.numero, a.ancien_numero), ("PRJ2611001", "PRJ2026-001"))
        self.assertEqual((b.numero, b.ancien_numero), ("PRJ2612002", "PRJ2026-002"))
        migration.renommer(apps, None)  # rejouée : rien ne bouge
        a.refresh_from_db()
        self.assertEqual(a.numero, "PRJ2611001")


class EquipeEtFormulairesTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_superuser("a1b2c3d4e5", "f@exemple.fr", "x", first_name="Camille", last_name="Martin")
        self.jp = personne("9f8e7d6c5b", "Jean-Pierre", "Durand")
        self.client.force_login(self.camille)
        self.projet = Projet.objects.create(nom="Réseau", client=Client.objects.create(nom="Garage"))

    def test_personnes_par_leur_nom_et_pas_par_leur_cle(self):
        html = str(TacheRapideForm()["assigne"])
        self.assertIn("Jean-Pierre Durand", html)
        self.assertNotIn("9f8e7d6c5b<", html)
        page = self.client.get(f"/projets/{self.projet.pk}/")
        self.assertContains(page, "Jean-Pierre Durand")
        self.assertNotContains(page, ">9f8e7d6c5b<")

    def test_plusieurs_membres(self):
        r = self.client.post(f"/projets/{self.projet.pk}/modifier/", {
            "nom": "Réseau", "client": self.projet.client_id, "responsable": self.camille.pk,
            "membres": [self.camille.pk, self.jp.pk]})
        self.assertRedirects(r, f"/projets/{self.projet.pk}/")
        self.assertEqual(set(self.projet.membres.all()), {self.camille, self.jp})
        self.assertEqual(self.projet.equipe(), [self.camille, self.jp])
        page = self.client.get(f"/projets/{self.projet.pk}/modifier/")
        self.assertContains(page, 'class="case-choix"')
        mes = self.client.get("/projets/?filtre=miens")
        self.assertContains(mes, "Réseau")

    def test_recherche_par_ancien_numero(self):
        Projet.objects.filter(pk=self.projet.pk).update(ancien_numero="PRJ2026-007")
        self.assertContains(self.client.get("/projets/?filtre=tous&q=2026-007"), "Réseau")


class PlanningTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_superuser("a1b2c3d4e5", "f@exemple.fr", "x", first_name="Camille", last_name="Martin")
        self.jp = personne("9f8e7d6c5b", "Jean-Pierre", "Durand")
        self.client.force_login(self.camille)
        self.lundi = date(2026, 12, 7)
        self.projet = Projet.objects.create(nom="Refonte réseau", client=Client.objects.create(nom="Garage des Alpes"),
                                            date_debut=self.lundi, date_fin_prevue=self.lundi + timedelta(days=9),
                                            responsable=self.camille, statut="en_cours")
        self.projet.membres.add(self.jp)
        self.cablage = Tache.objects.create(projet=self.projet, titre="Câblage", assigne=self.jp, debut=self.lundi,
                                            echeance=self.lundi + timedelta(days=1), estimation_min=14 * 60)
        self.baie = Tache.objects.create(projet=self.projet, titre="Baie", assigne=self.jp, echeance=self.lundi,
                                         heure=time(9, 0), estimation_min=90)

    def test_voies_et_charge(self):
        d = planning(self.lundi + timedelta(days=2), 14, [self.camille, self.jp])
        self.assertEqual(d["debut"], self.lundi)
        self.assertEqual(len(d["projets"]), 1)
        jp = d["ressources"][1]
        self.assertEqual(jp.voies, 2)  # câblage et baie le même lundi
        self.assertEqual(jp.charge[0], (7 * 60 + 90, "alerte"))  # 7 h de câblage + 1 h 30 de baie
        self.assertEqual(jp.charge[1], (7 * 60, "attention"))
        self.assertEqual(jp.charge[2], (0, ""))

    def test_ecran(self):
        r = self.client.get(f"/projets/planning/?du={self.lundi}&duree=14")
        self.assertContains(r, "Refonte réseau")
        self.assertContains(r, "Câblage")
        self.assertContains(r, "Jean-Pierre Durand")
        self.assertContains(r, "09:00")
        seul = self.client.get(f"/projets/planning/?du={self.lundi}&personne={self.camille.pk}")
        self.assertNotContains(seul, "Câblage")
        self.assertEqual(self.client.get("/projets/planning/?du=nimporte&duree=99").status_code, 200)


def choisir(code):
    """Agenda d'entreprise choisi dans l'assistant d'installation (étape Agenda)."""
    return mock.patch("agendas.code_choisi", return_value=code)


class FauxServeur:
    """Remplace fichiers.api.http(_json) dans agendas.fournisseurs : garde les requêtes, répond 'ok'."""

    def __init__(self, test, reponses=None):
        self.requetes, self.reponses = [], reponses or {}
        for nom in ("http", "http_json"):
            p = mock.patch(f"agendas.fournisseurs.{nom}", side_effect=self.repondre(nom))
            p.start()
            test.addCleanup(p.stop)

    def repondre(self, nom):
        def appel(methode, url, **kw):
            self.requetes.append((methode, url, kw.get("corps") or kw.get("json_corps")))
            for (m, morceau), reponse in self.reponses.items():
                if m == methode and morceau in url:
                    if isinstance(reponse, Exception):
                        raise reponse
                    return reponse
            return {"id": "ok", "access_token": "jeton", "expires_in": 3600} if nom == "http_json" else (200, {}, b"")
        return appel


@override_settings(**NEXTCLOUD)
class AgendaTests(TestCase):
    def setUp(self):
        self.jp = personne("9f8e7d6c5b", "Jean-Pierre", "Durand", email="jp@exemple.fr")
        self.projet = Projet.objects.create(nom="Refonte réseau", client=Client.objects.create(nom="Garage des Alpes"),
                                            date_debut=date(2026, 12, 7), responsable=self.jp, statut="en_cours")
        self.reglage = AgendaPlanning.objects.create(utilisateur=self.jp, agenda="psa-planning-jp",
                                                     fournisseur="nextcloud")
        self.serveur = FauxServeur(self)
        self.choix = choisir("nextcloud")
        self.choix.start()
        self.addCleanup(self.choix.stop)

    def test_tache_ecrite_puis_effacee(self):
        with self.captureOnCommitCallbacks(execute=True):
            t = Tache.objects.create(projet=self.projet, titre="Câblage", assigne=self.jp, echeance=date(2026, 12, 8),
                                     heure=time(14, 0), estimation_min=60)
        puts = [r for r in self.serveur.requetes if r[0] == "PUT"]
        self.assertEqual(len(puts), 2)  # le projet et la tâche
        ics = b"".join(r[2] for r in puts).decode()
        self.assertIn(f"SUMMARY:{self.projet.numero} - Garage des Alpes - Refonte réseau - Câblage", ics)
        self.assertIn("DTSTART;VALUE=DATE:20261207", ics)
        self.assertIn("/remote.php/dav/calendars/psa/psa-planning-jp/", puts[0][1])
        self.assertEqual(EvenementAgenda.objects.count(), 2)
        self.serveur.requetes.clear()
        with self.captureOnCommitCallbacks(execute=True):
            t.titre = "Câblage"  # rien ne change : rien n'est réécrit
            t.save()
        self.assertEqual([r for r in self.serveur.requetes if r[0] == "PUT"], [])
        with self.captureOnCommitCallbacks(execute=True):
            t.statut = Tache.Statut.ANNULEE
            t.save()
        self.assertEqual([r[0] for r in self.serveur.requetes], ["DELETE"])
        self.assertFalse(EvenementAgenda.objects.filter(cle=f"tache:{t.pk}").exists())

    def test_nextcloud_cree_et_partage(self):
        reglage = AgendaPlanning.objects.create(utilisateur=personne("x1", "Lou", "Petit"), identifiant="lpetit")
        agenda.preparer(reglage)
        self.assertEqual([r[0] for r in self.serveur.requetes], ["MKCALENDAR", "POST"])
        self.assertIn(b"principal:principals/users/lpetit", self.serveur.requetes[1][2])
        self.assertTrue(reglage.cree_par_psa and reglage.pret)
        self.assertEqual(reglage.fournisseur, "nextcloud")

    def test_aucun_agenda_connecte(self):
        with choisir(""):
            self.assertFalse(agenda.actif())
            with self.captureOnCommitCallbacks(execute=True):
                Tache.objects.create(projet=self.projet, titre="Câblage", assigne=self.jp, echeance=date(2026, 12, 8))
            with self.assertRaises(agenda.AgendaIndisponible):
                agenda.preparer(self.reglage)
        self.assertEqual(self.serveur.requetes, [])

    @override_settings(AGENDA_CALDAV_URL="", AGENDA_CALDAV_UTILISATEUR="psa@exemple.fr", AGENDA_CALDAV_MOT_DE_PASSE="x")
    def test_infomaniak_agenda_partage_par_la_personne(self):
        url = "https://sync.infomaniak.com/calendars/PSA0001/1234-abcd/"
        reglage = AgendaPlanning.objects.create(utilisateur=personne("x2", "Lou", "Petit"))
        with choisir("infomaniak"):
            with self.assertRaises(agenda.AgendaIndisponible):  # l'adresse de l'agenda partagé est obligatoire
                agenda.preparer(reglage)
            reglage.agenda = url
            agenda.preparer(reglage)
            self.assertFalse(reglage.cree_par_psa)
            self.projet.membres.add(reglage.utilisateur)
            self.serveur.requetes.clear()
            agenda.synchroniser(reglage)
        (methode, adresse, corps), = self.serveur.requetes
        self.assertEqual(methode, "PUT")
        self.assertTrue(adresse.startswith(url + "psa-projet-"))
        self.assertIn(b"TRANSP:TRANSPARENT", corps)

    @override_settings(AGENDA_CALDAV_URL="https://dav.exemple.fr/dav/calendars/psa",
                       AGENDA_CALDAV_UTILISATEUR="psa", AGENDA_CALDAV_MOT_DE_PASSE="x")
    def test_caldav_chemin_relatif(self):
        with choisir("caldav"):
            f = agenda.fournisseur()
            self.assertEqual(f.url_agenda("planning-lou"), "https://dav.exemple.fr/dav/calendars/psa/planning-lou/")
            self.assertEqual(f.url_agenda("https://autre.fr/cal/x"), "https://autre.fr/cal/x/")

    @override_settings(AGENDA_M365_LOCATAIRE="exemple.onmicrosoft.com", AGENDA_M365_CLIENT_ID="id",
                       AGENDA_M365_SECRET="x")
    def test_microsoft365(self):
        from fichiers.api import ErreurServeurFichiers
        with choisir("microsoft365"):
            agenda.preparer(self.reglage.__class__.objects.create(utilisateur=personne("x3", "Lou", "Petit",
                                                                                        email="lou@exemple.fr")))
            creation = [r for r in self.serveur.requetes if "/calendars" in r[1]][0]
            self.assertEqual(creation[:2], ("POST", "https://graph.microsoft.com/v1.0/users/lou%40exemple.fr/calendars"))
            self.reglage.agenda, self.reglage.identifiant = "", ""
            agenda.preparer(self.reglage)
            self.assertEqual((self.reglage.agenda, self.reglage.fournisseur), ("ok", "microsoft365"))
            self.serveur.requetes.clear()
            Tache.objects.create(projet=self.projet, titre="Câblage", assigne=self.jp, echeance=date(2026, 12, 8),
                                 heure=time(14, 0), estimation_min=90)
            agenda.synchroniser(self.reglage)
            ecrits = [r for r in self.serveur.requetes if r[0] == "POST" and "/events" in r[1]]
            self.assertEqual(len(ecrits), 2)
            tache = next(c for _, _, c in ecrits if not c["isAllDay"])
            self.assertEqual((tache["showAs"], tache["end"]["timeZone"]), ("busy", "UTC"))
            # Événement effacé à la main dans Outlook : recréé au lieu d'échouer.
            self.serveur.reponses[("PATCH", "/events/")] = ErreurServeurFichiers("réponse 404 de graph")
            EvenementAgenda.objects.update(empreinte="")
            self.serveur.requetes.clear()
            agenda.synchroniser(self.reglage)
            self.assertEqual([r[0] for r in self.serveur.requetes if "/events" in r[1]], ["PATCH", "POST"] * 2)

    def test_google(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        import json
        cle = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
        with override_settings(AGENDA_GOOGLE_CLE_JSON=json.dumps({"client_email": "psa@projet.iam.gserviceaccount.com",
                                                                  "private_key": cle})), choisir("google"):
            self.reglage.agenda = ""
            agenda.preparer(self.reglage)
            self.assertEqual(self.reglage.fournisseur, "google")
            agenda.synchroniser(self.reglage)
        jeton = self.serveur.requetes[0]
        self.assertEqual(jeton[1], "https://oauth2.googleapis.com/token")
        ecrit = [r for r in self.serveur.requetes if r[1].endswith("/calendars/ok/events")]
        self.assertEqual(ecrit[0][2]["start"], {"date": "2026-12-07"})
        self.assertEqual(ecrit[0][2]["transparency"], "transparent")

    def test_ecran_mon_agenda(self):
        from droits.models import GroupeAuthentik
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(self.jp)
        self.client.force_login(self.jp)
        page = self.client.get("/projets/planning/mon-agenda/")
        self.assertContains(page, "Mon agenda de planning")
        self.assertContains(page, "Nextcloud")
        r = self.client.post("/projets/planning/mon-agenda/", {"identifiant": "jp", "agenda": "psa-planning-jp",
                                                                 "actif": "on"})
        self.assertRedirects(r, "/projets/planning/mon-agenda/")
        self.assertTrue(any(m == "PUT" for m, *_ in self.serveur.requetes))
        with choisir(""):
            self.assertContains(self.client.get("/projets/planning/mon-agenda/"), "Aucun agenda d")
