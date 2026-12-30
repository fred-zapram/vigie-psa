from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings

from clients.models import Client, Site, TrancheDeplacement, creer_grille_exemple, prix_deplacement


class GrilleVideTests(TestCase):
    def test_installation_neuve_sans_grille_tout_est_sur_devis(self):
        self.assertEqual(TrancheDeplacement.objects.count(), 0)
        self.assertIsNone(prix_deplacement(3))


class GrilleDeplacementTests(TestCase):
    """Grille d'exemple, distances aller-retour."""

    def setUp(self):
        creer_grille_exemple()

    def test_grille_d_exemple_jamais_en_double(self):
        creer_grille_exemple()
        self.assertEqual(TrancheDeplacement.objects.count(), 5)

    @override_settings(DEPLACEMENT_MAJORATION_MONTAGNE=10)
    def test_majoration_montagne_reglable(self):
        self.assertEqual(prix_deplacement(25, montagne=True), Decimal("33.00"))

    def test_tranches(self):
        cas = [(0, "0.00"), (4.9, "0.00"), (5, "15.00"), (19.9, "15.00"), (20, "30.00"),
               (34.9, "30.00"), (35, "50.00"), (49.9, "50.00")]
        for km, attendu in cas:
            with self.subTest(km=km):
                self.assertEqual(prix_deplacement(km), Decimal(attendu))

    def test_au_dela_de_50_km_sur_devis(self):
        self.assertIsNone(prix_deplacement(50))
        self.assertIsNone(prix_deplacement(120))

    def test_montagne_puis_peage(self):
        # 30 € + 30 % = 39 €, puis + 6,40 € de péage
        self.assertEqual(prix_deplacement(25, montagne=True, peage_ar=Decimal("6.40")), Decimal("45.40"))

    def test_grille_modifiable(self):
        TrancheDeplacement.objects.filter(jusqu_a_km=20).update(prix=Decimal("18"))
        self.assertEqual(prix_deplacement(10), Decimal("18.00"))

    def test_site_sans_distance(self):
        c = Client.objects.create(nom="Martin Paul", type=Client.Type.PARTICULIER)
        self.assertIsNone(Site.objects.create(client=c).prix_deplacement())


ZAPRAM = [(20, "0", "15", None), (40, "15", "30", None), (60, "25", "50", None), (100, "50", "80", 120),
          (None, None, None, None)]


def grille_double():
    for km, particulier, entreprise, minimum in ZAPRAM:
        TrancheDeplacement.objects.create(jusqu_a_km=km, prix_particulier=particulier, prix=entreprise,
                                          minimum_particulier_min=minimum)


class GrilleParticuliersEntreprisesTests(TestCase):
    def setUp(self):
        grille_double()
        self.part = Client.objects.create(nom="Martin Paul", type=Client.Type.PARTICULIER)
        self.pro = Client.objects.create(nom="Menuiserie")

    def test_chacun_son_prix(self):
        cas = [(19.9, "0.00", "15.00"), (20, "15.00", "30.00"), (40, "25.00", "50.00"), (99, "50.00", "80.00")]
        for km, particulier, entreprise in cas:
            with self.subTest(km=km):
                self.assertEqual(Site(client=self.part, distance_ar_km=km).prix_deplacement(), Decimal(particulier))
                self.assertEqual(Site(client=self.pro, distance_ar_km=km).prix_deplacement(), Decimal(entreprise))
        self.assertIsNone(Site(client=self.part, distance_ar_km=100).prix_deplacement())

    @override_settings(DEPLACEMENT_MAJORATION_MONTAGNE=15)
    def test_montagne(self):
        self.assertEqual(prix_deplacement(30, montagne=True, particulier=True), Decimal("17.25"))
        self.assertEqual(prix_deplacement(30, montagne=True), Decimal("34.50"))

    def test_minimum_sur_place(self):
        loin = Site(client=self.part, distance_ar_km=70)
        self.assertEqual(loin.minimum_sur_place(), 120)
        self.assertIsNone(Site(client=self.part, distance_ar_km=50).minimum_sur_place())
        self.assertIsNone(Site(client=self.part).minimum_sur_place())
        self.assertIsNone(Site(client=self.pro, distance_ar_km=70).minimum_sur_place())
        self.part.cesu = True
        self.assertIsNone(loin.minimum_sur_place())


class EcranGrilleTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("chef", password="x")
        self.client.force_login(self.admin)

    def envoyer(self, lignes, au_dela=("", "", "")):
        d = {"zones-TOTAL_FORMS": len(lignes), "zones-INITIAL_FORMS": 0}
        for i, (aller, particulier, minimum, prix) in enumerate(lignes):
            d.update({f"zones-{i}-aller": aller, f"zones-{i}-prix_particulier": particulier,
                      f"zones-{i}-minimum": minimum, f"zones-{i}-prix": prix})
        d.update(zip(("au_dela-prix_particulier", "au_dela-minimum", "au_dela-prix"), au_dela))
        return self.client.post("/deplacements/grille/", d)

    def test_enregistrer_puis_relire(self):
        creer_grille_exemple()
        r = self.envoyer([("10", "0", "", "15"), ("20", "15", "", "30"), ("50", "50", "2", "80"),
                          ("30", "25", "", "50"), ("", "", "", "")])
        self.assertRedirects(r, "/deplacements/")
        lues = [(t.jusqu_a_km, t.prix_particulier, t.minimum_particulier_min, t.prix)
                for t in TrancheDeplacement.objects.all()]
        self.assertEqual(lues, [(20, 0, None, 15), (40, 15, None, 30), (60, 25, None, 50), (100, 50, 120, 80),
                                (None, None, None, None)])
        page = self.client.get("/deplacements/?distance=70&particulier=on")
        for texte in ("Moins de 10 km", "De 30 à 50 km", "De 60 à 100 km", "Plus de 50 km", "2 h minimum sur place"):
            self.assertContains(page, texte)
        self.assertContains(self.client.get("/deplacements/grille/"), 'name="zones-3-aller"')

    def test_saisies_refusees(self):
        creer_grille_exemple()
        for lignes in ([("10", "0", "", "15"), ("10", "5", "", "15")], [("", "5", "", "15")], [("7.3", "5", "", "15")],
                       [("10", "-5", "", "15")]):
            with self.subTest(lignes=lignes):
                self.assertEqual(self.envoyer(lignes).status_code, 200)
                self.assertEqual(TrancheDeplacement.objects.count(), 5)

    def test_reserve_aux_administrateurs(self):
        self.admin.is_superuser = False
        self.admin.is_staff = True
        self.admin.save()
        self.assertNotEqual(self.client.get("/deplacements/grille/").status_code, 200)


class RepriseDesPrixTests(TransactionTestCase):
    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_la_grille_commune_vaut_pour_les_deux(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("clients", "0017_temps_inclus")])
        ancien = executor.loader.project_state([("clients", "0017_temps_inclus")]).apps
        ancien.get_model("clients", "TrancheDeplacement").objects.create(jusqu_a_km=20, prix=Decimal("15"))
        executor = MigrationExecutor(connection)
        executor.migrate([("clients", "0018_grille_particuliers_entreprises")])
        self.assertEqual(TrancheDeplacement.objects.get().prix_particulier, Decimal("15"))
