from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from achats.models import ArticleFournisseur, Fournisseur, ReglageStock
from catalogue.models import Article, PrixAchat, chercher_doublons, cle_reference, marque_connue

AVEC = override_settings(PSA_OPTIONS=frozenset({"achats_stock"}))
SANS = override_settings(PSA_OPTIONS=frozenset())


class ModeleTests(TestCase):
    def test_marque_apprise(self):
        Article.objects.create(libelle="Borne U7", marque="Ubiquiti")
        a = Article.objects.create(libelle="Switch", marque="  ubiquiti ")
        self.assertEqual(a.marque, "Ubiquiti")
        self.assertEqual(marque_connue("UBIQUITI"), "Ubiquiti")
        self.assertEqual(marque_connue("Netgear"), "Netgear")

    def test_reference_comparable(self):
        self.assertEqual(cle_reference("mw-123 fn/a"), "MW123FNA")

    def test_doublons_par_reference_fabricant_et_ean(self):
        a = Article.objects.create(libelle="MacBook Air", marque="Apple", reference_fabricant="MW123FN/A")
        b = Article.objects.create(libelle="Écran", ean="0195949000000")
        self.assertEqual(chercher_doublons("mw123-fn/a", "apple"), [a])
        self.assertEqual(chercher_doublons("MW123FNA", ""), [a])
        self.assertEqual(chercher_doublons("MW123FNA", "Lenovo"), [])  # même réf., autre marque
        self.assertEqual(chercher_doublons("", "", "0195949000000"), [b])
        self.assertEqual(chercher_doublons("MW123FNA", "", exclure=a.pk), [])

    def test_historique_du_prix_d_achat(self):
        a = Article.objects.create(libelle="Câble", prix_achat_ht=Decimal("2"))
        a.libelle = "Câble RJ45"
        a.save()  # prix inchangé : pas de nouvelle ligne
        a.prix_achat_ht = Decimal("2.40")
        a.save()
        self.assertEqual([p.prix for p in a.historique_prix.all()], [Decimal("2.40"), Decimal("2")])

    def test_historique_des_prix_fournisseurs(self):
        a = Article.objects.create(libelle="Portable")
        f = Fournisseur.objects.create(nom="Grossiste Exemple")
        t = ArticleFournisseur.objects.create(article=a, fournisseur=f, prix_achat=Decimal("650"))
        t.prix_achat = Decimal("630")
        t.save()
        sources = list(a.historique_prix.values_list("source", "prix", "fournisseur"))
        self.assertEqual(sources[0], (PrixAchat.Source.FOURNISSEUR, Decimal("630"), "Grossiste Exemple"))
        self.assertEqual(len(sources), 2)

    def test_dimensions(self):
        a = Article(libelle="Routeur", longueur_cm=Decimal("30"), largeur_cm=Decimal("20"),
                    hauteur_cm=Decimal("4.5"))
        self.assertEqual(a.dimensions, "30 × 20 × 4,5 cm")
        self.assertEqual(a.volume_dm3, Decimal("2.70"))


class EcransTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "admin@exemple.fr", "x")
        self.client.force_login(self.admin)

    def donnees(self, **extra):
        d = {"type": "produit", "libelle": "Borne Wi-Fi U7 Pro", "reference": "", "actif": "on",
             "marque": "Ubiquiti", "reference_fabricant": "U7-PRO", "ean": "", "fournisseur": "",
             "prix_achat_ht": "160", "prix_vente_ht": "229", "taux_tva": "20", "unite": "piece",
             "longueur_cm": "22", "largeur_cm": "22", "hauteur_cm": "5", "poids_kg": "0.65", "description": "",
             "mode_tarif": "unitaire", "paliers-TOTAL_FORMS": "0", "paliers-INITIAL_FORMS": "0"}
        d.update(extra)
        return d

    @SANS
    def test_creer_un_article_sans_le_module_achats(self):
        r = self.client.post("/produits/nouveau/", self.donnees())
        a = Article.objects.get(libelle="Borne Wi-Fi U7 Pro")
        self.assertRedirects(r, f"/produits/{a.pk}/")
        self.assertEqual(a.poids_kg, Decimal("0.65"))
        self.assertEqual(a.historique_prix.get().par, self.admin)
        page = self.client.get(f"/produits/{a.pk}/")
        self.assertContains(page, "22 × 22 × 5 cm")

    @SANS
    def test_doublon_bloque_puis_confirme(self):
        existant = Article.objects.create(libelle="U7 Pro", marque="Ubiquiti", reference_fabricant="U7PRO")
        avant = Article.objects.count()
        r = self.client.post("/produits/nouveau/", self.donnees())
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "semble déjà exister")
        self.assertContains(r, f"/produits/{existant.pk}/")
        self.assertEqual(Article.objects.count(), avant)
        r = self.client.post("/produits/nouveau/", self.donnees(meme_article_non="on"))
        self.assertEqual(Article.objects.count(), avant + 1)

    @SANS
    def test_controle_en_direct(self):
        existant = Article.objects.create(libelle="U7 Pro", marque="Ubiquiti", reference_fabricant="U7PRO")
        d = self.client.get("/produits/doublons/", {"reference_fabricant": "u7-pro"}).json()
        self.assertEqual(d["articles"][0]["reference"], existant.reference)
        d = self.client.get("/produits/doublons/", {"reference_fabricant": "u7-pro", "exclure": existant.pk}).json()
        self.assertEqual(d["articles"], [])

    @AVEC
    def test_plusieurs_fournisseurs_et_suivi_serie(self):
        f1 = Fournisseur.objects.create(nom="Grossiste A")
        f2 = Fournisseur.objects.create(nom="Grossiste B")
        d = self.donnees(suivi_serie="on")
        d.pop("fournisseur")
        d.update({"tarifs-TOTAL_FORMS": "2", "tarifs-INITIAL_FORMS": "0",
                  "tarifs-0-fournisseur": f1.pk, "tarifs-0-reference": "A-U7", "tarifs-0-prix_achat": "158",
                  "tarifs-0-devise": "EUR", "tarifs-0-principal": "on",
                  "tarifs-1-fournisseur": f2.pk, "tarifs-1-reference": "B-U7", "tarifs-1-prix_achat": "162",
                  "tarifs-1-devise": "EUR"})
        r = self.client.post("/produits/nouveau/", d)
        a = Article.objects.get(libelle="Borne Wi-Fi U7 Pro")
        self.assertRedirects(r, f"/produits/{a.pk}/")
        self.assertEqual(a.tarifs_fournisseurs.count(), 2)
        self.assertEqual(a.fournisseur, "Grossiste A")
        self.assertTrue(ReglageStock.objects.get(article=a).suivi_serie)
        page = self.client.get(f"/produits/{a.pk}/")
        self.assertContains(page, "Grossiste B")
        self.assertContains(page, "Suivis")

    @AVEC
    def test_un_seul_fournisseur_habituel(self):
        f1 = Fournisseur.objects.create(nom="Grossiste A")
        f2 = Fournisseur.objects.create(nom="Grossiste B")
        d = self.donnees()
        d.pop("fournisseur")
        d.update({"tarifs-TOTAL_FORMS": "2", "tarifs-INITIAL_FORMS": "0",
                  "tarifs-0-fournisseur": f1.pk, "tarifs-0-prix_achat": "158", "tarifs-0-devise": "EUR",
                  "tarifs-0-principal": "on",
                  "tarifs-1-fournisseur": f2.pk, "tarifs-1-prix_achat": "162", "tarifs-1-devise": "EUR",
                  "tarifs-1-principal": "on"})
        r = self.client.post("/produits/nouveau/", d)
        self.assertContains(r, "Un seul fournisseur habituel")
        self.assertFalse(Article.objects.filter(libelle="Borne Wi-Fi U7 Pro").exists())


class PaliersEcranTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("admin", "admin@exemple.fr", "x"))

    @SANS
    def test_saisir_une_table_de_correspondance(self):
        d = {"type": "service", "libelle": "Sauvegarde distante", "reference": "", "actif": "on", "marque": "",
             "reference_fabricant": "", "ean": "", "fournisseur": "", "prix_achat_ht": "", "prix_vente_ht": "",
             "taux_tva": "20", "unite": "mois", "recurrent": "on", "mode_tarif": "paliers_forfait",
             "description": "", "paliers-TOTAL_FORMS": "2", "paliers-INITIAL_FORMS": "0",
             "paliers-0-seuil": "1", "paliers-0-prix": "10", "paliers-1-seuil": "2", "paliers-1-prix": "18"}
        r = self.client.post("/produits/nouveau/", d)
        a = Article.objects.get(libelle="Sauvegarde distante")
        self.assertRedirects(r, f"/produits/{a.pk}/")
        self.assertEqual(a.calculer_prix(2)["total"], Decimal("18.00"))
        self.assertContains(self.client.get(f"/produits/{a.pk}/"), "Jusqu")

    @SANS
    def test_plancher_incomplet_refuse(self):
        d = {"type": "service", "libelle": "Infogérance", "reference": "", "actif": "on", "taux_tva": "20",
             "unite": "piece", "mode_tarif": "plancher", "forfait_plancher": "150",
             "paliers-TOTAL_FORMS": "0", "paliers-INITIAL_FORMS": "0"}
        r = self.client.post("/produits/nouveau/", d)
        self.assertContains(r, "Nécessaire pour un forfait plancher")
