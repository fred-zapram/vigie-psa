"""Vues du pipeline : pistes visibles, colonnes, tableau, prévision, priorités."""
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from clients.models import Client
from commercial import vues
from commercial.models import Activite, Etape, LigneProposition, Opportunite, Piste, Proposition


class VuesDuPipelineTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", password="x", is_staff=True, is_superuser=True)
        self.hugo = User.objects.create_user("hugo", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(self.camille)
        self.garage = Client.objects.create(nom="Garage des Alpes", statut="prospect")
        self.etapes = list(Etape.objects.filter(nature="en_cours"))
        self.jour = timezone.localdate()

    def affaire(self, intitule, relance=5, **k):
        o = Opportunite.objects.create(**{"client": self.garage, "intitule": intitule, "etape": self.etapes[0],
                                          "montant_ht": 1000, "responsable": self.camille, **k})
        if relance is not None:
            Activite.objects.create(opportunite=o, objet="Rappeler", echeance=self.jour + timedelta(days=relance))
        return o

    def fetch(self, url, **donnees):
        return self.client.post(url, donnees, HTTP_X_REQUESTED_WITH="fetch")

    def test_pistes_dans_toutes_les_vues_hors_montants(self):
        self.affaire("Réseau")
        Piste.objects.create(nom="Demande visible")
        Piste.objects.create(nom="Demande qualifiée à la main", statut="qualifiee")
        Piste.objects.create(nom="Demande écartée", statut="ecartee", motif_ecart="Hors zone")
        Piste.objects.create(nom="Demande convertie", client=self.garage).convertir()
        for vue in ("colonnes", "tableau", "priorites"):
            with self.subTest(vue=vue):
                r = self.client.get("/pipeline/", {"vue": vue})
                self.assertContains(r, "Demande visible")
                self.assertContains(r, "Demande qualifiée à la main")
                self.assertNotContains(r, "Demande écartée")
                self.assertEqual(len(r.context["pistes"]), 2)
                self.assertEqual((r.context["nombre"], r.context["total"]), (2, 1000))

    def test_vue_retenue_par_personne(self):
        self.assertTemplateUsed(self.client.get("/pipeline/"), "commercial/pipeline/colonnes.html")
        self.client.get("/pipeline/?vue=prevision")
        self.assertTemplateUsed(self.client.get("/pipeline/"), "commercial/pipeline/prevision.html")
        self.assertTemplateUsed(self.client.get("/pipeline/?vue=inconnue"), "commercial/pipeline/prevision.html")
        self.client.force_login(self.hugo)
        self.assertTemplateUsed(self.client.get("/pipeline/"), "commercial/pipeline/colonnes.html")

    def test_filtres(self):
        self.affaire("Réseau")
        self.affaire("Téléphonie", responsable=self.hugo)
        self.affaire("Serveur", responsable=None)
        for filtre, attendues in [({"commercial": "moi"}, {"Réseau"}), ({"commercial": self.hugo.pk}, {"Téléphonie"}),
                                  ({"commercial": "aucun"}, {"Serveur"}), ({"q": "télé"}, {"Téléphonie"}),
                                  ({"q": "garage"}, {"Réseau", "Téléphonie", "Serveur"}),
                                  ({"commercial": "²"}, {"Réseau", "Téléphonie", "Serveur"})]:
            with self.subTest(filtre=filtre):
                r = self.client.get("/pipeline/", {"vue": "tableau", **filtre})
                self.assertEqual({o.intitule for g in r.context["groupes"] for o in g["affaires"]}, attendues)

    def test_tris_du_tableau(self):
        self.affaire("Petite", montant_ht=100, cloture_prevue=self.jour)
        self.affaire("Grosse", montant_ht=9000)
        for tri, premiere in [("valeur", "Grosse"), ("cloture", "Petite"), ("relance", None), ("age", None), ("x", None)]:
            with self.subTest(tri=tri):
                r = self.client.get("/pipeline/", {"vue": "tableau", "tri": tri})
                self.assertEqual(r.status_code, 200)
                if premiere:
                    self.assertEqual(r.context["groupes"][0]["affaires"][0].intitule, premiere)

    def test_piste_glissee_vers_une_etape(self):
        p = Piste.objects.create(nom="Sauvegarde", societe="Cabinet Perrin")
        self.assertEqual(self.fetch(f"/pistes/{p.pk}/convertir/", etape=self.etapes[1].pk).json(), {"ok": True})
        self.assertEqual(Opportunite.objects.get(piste=p).etape, self.etapes[1])
        # Double envoi : toujours une seule affaire.
        self.fetch(f"/pistes/{p.pk}/convertir/", etape=self.etapes[1].pk)
        self.assertEqual(Opportunite.objects.filter(piste=p).count(), 1)
        # Une piste ne se gagne ni ne se perd sans être devenue une affaire.
        autre = Piste.objects.create(nom="Autre")
        gagnee = Etape.objects.get(nature="gagnee")
        self.assertEqual(self.fetch(f"/pistes/{autre.pk}/convertir/", etape=gagnee.pk).status_code, 404)
        self.assertFalse(autre.opportunites.exists())

    def test_cloture_depuis_le_tableau_et_la_prevision(self):
        o = self.affaire("Réseau", cloture_prevue=date(2030, 1, 31))
        url = f"/affaires/{o.pk}/cloture/"
        for donnees, attendue in [({"date": "2030-03-15"}, date(2030, 3, 15)), ({"etape": "2030-02"}, date(2030, 2, 15)),
                                  ({"etape": ""}, None), ({"etape": "2030-02"}, date(2030, 2, 28)), ({"date": ""}, None)]:
            self.assertEqual(self.fetch(url, **donnees).status_code, 200)
            o.refresh_from_db()
            self.assertEqual(o.cloture_prevue, attendue)
        for faux in ({"date": "demain"}, {"etape": "2030-13"}):
            self.assertEqual(self.fetch(url, **faux).status_code, 400)

    def test_mois_en_cours_jamais_dans_le_passe(self):
        with mock.patch("commercial.vues.timezone.localdate", return_value=date(2030, 5, 20)):
            self.assertEqual(vues.date_dans_le_mois("2030-05", date(2030, 7, 3)), date(2030, 5, 20))
            self.assertEqual(vues.date_dans_le_mois("2030-05", date(2030, 7, 25)), date(2030, 5, 25))

    def test_prevision_par_mois(self):
        with mock.patch("django.utils.timezone.localdate", return_value=date(2030, 11, 20)):
            for nom, jour in [("Retard", date(2030, 11, 19)), ("Mois", date(2030, 11, 20)), ("Hiver", date(2031, 1, 5)),
                              ("Loin", date(2031, 3, 1)), ("Sans", None)]:
                self.affaire(nom, cloture_prevue=jour)
            r = self.client.get("/pipeline/?vue=prevision")
        self.assertEqual([(c["genre"], c.get("cle"), [o.intitule for o in c["affaires"]]) for c in r.context["colonnes"]],
                         [("retard", None, ["Retard"]), ("mois", "2030-11", ["Mois"]), ("mois", "2030-12", []),
                          ("mois", "2031-01", ["Hiver"]), ("mois", "2031-02", []), ("tard", None, ["Loin"]),
                          ("sans", "", ["Sans"])])
        self.assertEqual((r.context["colonnes"][0]["valeur"], r.context["colonnes"][0]["pondere"]), (1000, 100))

    def test_priorites_une_seule_fois_par_affaire(self):
        self.affaire("Tranquille")
        self.affaire("Oubliée", relance=-2, cloture_prevue=self.jour - timedelta(days=1))
        self.affaire("Dépassée", cloture_prevue=self.jour - timedelta(days=1))
        self.affaire("Endormie", relance=None)
        self.affaire("Bloquée", etape_depuis=self.jour - timedelta(days=31))
        expiree = self.affaire("Devis")
        prop = Proposition.objects.create(opportunite=expiree)
        LigneProposition.objects.create(proposition=prop, libelle="Audit", quantite=1, prix_unitaire=650)
        Proposition.objects.filter(pk=prop.pk).update(statut="envoyee", validite=self.jour - timedelta(days=1))
        r = self.client.get("/pipeline/?vue=priorites")
        self.assertEqual({g["code"]: [o.intitule for o in g["affaires"]] for g in r.context["groupes"]},
                         {"relance": ["Oubliée"], "cloture": ["Dépassée"], "devis": ["Devis"],
                          "endormie": ["Endormie"], "bloquee": ["Bloquée"]})
        self.assertEqual(r.context["a_traiter"], 5)

    def test_anciennete_a_l_etape(self):
        o = self.affaire("Réseau", etape_depuis=self.jour - timedelta(days=40))
        o.changer_etape(o.etape)
        self.assertEqual(o.etape_depuis, self.jour - timedelta(days=40))
        o.changer_etape(self.etapes[1])
        o.refresh_from_db()
        self.assertEqual(o.etape_depuis, self.jour)

    def test_commercial_depuis_le_tableau(self):
        o = self.affaire("Réseau")
        self.assertEqual(self.fetch(f"/affaires/{o.pk}/commercial/", responsable=self.hugo.pk).json(), {"ok": True})
        o.refresh_from_db()
        self.assertEqual(o.responsable, self.hugo)

    def test_nombre_de_requetes_stable(self):
        self.affaire("Une")
        self.client.get("/pipeline/?vue=tableau")
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as avant:
            self.client.get("/pipeline/")
        for i in range(5):
            self.affaire(f"Affaire {i}")
        with CaptureQueriesContext(connection) as apres:
            self.client.get("/pipeline/")
        self.assertEqual(len(avant), len(apres))
