"""Lot 5 : bilan carbone du matériel fourni (ADEME par catégorie, valeur fabricant prioritaire)."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from catalogue.carbone import bilan
from catalogue.models import Article, CategorieCarbone
from clients.models import Client
from commandes.models import BonCommande, LigneBonCommande


class EmpreinteTests(TestCase):
    def test_categories_ademe_installees(self):
        portable = CategorieCarbone.objects.get(nom="Ordinateur portable")
        self.assertEqual(portable.facteur, Decimal("160"))
        self.assertIn("ADEME", portable.source)

    def test_valeur_fabricant_prioritaire(self):
        cat = CategorieCarbone.objects.get(nom="Ordinateur portable")
        a = Article.objects.create(libelle="Portable A", categorie_carbone=cat)
        self.assertEqual(a.empreinte_kgco2e, Decimal("160"))
        a.empreinte_fabricant = Decimal("212.5")
        self.assertEqual(a.empreinte_kgco2e, Decimal("212.5"))
        self.assertEqual(a.source_empreinte, "Fabricant")

    def test_facteur_au_kg(self):
        cat = CategorieCarbone.objects.create(nom="Équipement réseau", facteur=Decimal("20"), base="kg")
        a = Article.objects.create(libelle="Switch", categorie_carbone=cat)
        self.assertIsNone(a.empreinte_kgco2e)  # pas de poids, pas d'estimation
        a.poids_kg = Decimal("1.5")
        self.assertEqual(a.empreinte_kgco2e, Decimal("30.000"))

    def test_sans_categorie(self):
        self.assertIsNone(Article.objects.create(libelle="Câble").empreinte_kgco2e)


class BilanTests(TestCase):
    def setUp(self):
        self.pro = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.autre = Client.objects.create(nom="Boulangerie Rival", statut="client")
        cat = CategorieCarbone.objects.get(nom="Ordinateur portable")
        self.mac = Article.objects.create(libelle="MacBook Air", type="produit", categorie_carbone=cat)
        self.cable = Article.objects.create(libelle="Câble HDMI", type="produit")

    def bc(self, client, statut=BonCommande.Statut.CONFIRME, **ligne):
        bc = BonCommande.objects.create(client=client, statut=statut)
        LigneBonCommande.objects.create(bon_commande=bc, type="produit", prix_unitaire=1, **ligne)
        return bc

    def test_quantite_realisee_et_statuts(self):
        self.bc(self.pro, article=self.mac, libelle="MacBook", quantite=3, quantite_realisee=2)
        self.bc(self.pro, statut=BonCommande.Statut.BROUILLON, article=self.mac, libelle="MacBook", quantite=5)
        self.bc(self.pro, statut=BonCommande.Statut.ANNULE, article=self.mac, libelle="MacBook", quantite=5)
        self.bc(self.autre, article=self.mac, libelle="MacBook", quantite=1)
        self.bc(self.pro, article=self.cable, libelle="Câble", quantite=4)
        b = bilan(clients=[self.pro])
        self.assertEqual(b["total"], Decimal("320"))  # 2 posés × 160
        self.assertEqual([a.libelle for a in b["sans_donnee"]], ["Câble HDMI"])
        self.assertEqual(bilan()["total"], Decimal("480"))

    def test_page_interne(self):
        self.bc(self.pro, article=self.mac, libelle="MacBook", quantite=1)
        self.client.force_login(User.objects.create_superuser("admin", "a@exemple.fr", "x"))
        r = self.client.get("/produits/carbone/")
        self.assertContains(r, "MacBook Air")
        self.assertContains(r, "Menuiserie Duval")
        self.assertContains(r, "Câble HDMI", count=0)  # aucune ligne de câble vendue
