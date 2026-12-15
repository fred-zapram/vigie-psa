"""Lot 2 : les quantités réellement livrées ou posées font la facture de solde."""
from decimal import Decimal

from django.test import TestCase, override_settings

from achats.models import BonLivraison, Entrepot, LigneLivraison, ajuster
from catalogue.models import Article
from clients.models import Client
from commandes.models import BonCommande, LigneBonCommande
from facturation import services
from facturation.models import Facture

from .test_facturation import devis


@override_settings(PSA_OPTIONS=frozenset({"achats_stock"}))
class QuantitesRealisees(TestCase):
    def setUp(self):
        self.client_pro = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.mac = Article.objects.create(libelle="MacBook Air", type="produit", prix_vente_ht=Decimal("1000"))
        self.borne = Article.objects.create(libelle="Borne Wi-Fi", type="produit", prix_vente_ht=Decimal("200"))
        self.prop = devis(self.client_pro)
        self.e = self.prop.echeancier
        self.e.acomptes.delete()  # facture totale, sans acompte
        self.bc = BonCommande.objects.get(proposition=self.prop)
        self.entrepot = Entrepot.par_defaut()
        ajuster(self.mac, self.entrepot, 5)
        ajuster(self.borne, self.entrepot, 5)

    def test_sans_ajustement_le_solde_suit_le_devis(self):
        self.assertIsNone(self.e.bon_commande_ajuste)
        f = services.preparer_solde(self.e)
        self.assertEqual(f.total_ht, Decimal("2500.00"))

    def test_bl_ajuste_et_complete_puis_facture(self):
        bl = BonLivraison.depuis_bon_commande(self.bc)
        ligne_mac = bl.lignes.get(article=self.mac)
        ligne_mac.quantite = 1  # un seul portable posé sur les deux commandés
        ligne_mac.save()
        LigneLivraison.objects.create(bon_livraison=bl, article=self.borne, libelle="Borne Wi-Fi", quantite=2)
        bl.valider()

        lmac = self.bc.lignes.get(article=self.mac)
        self.assertEqual((lmac.quantite, lmac.quantite_realisee, lmac.ecart), (2, 1, -1))
        ajout = self.bc.lignes.get(ajoutee=True)
        self.assertEqual((ajout.article, ajout.quantite_realisee, ajout.prix_unitaire),
                         (self.borne, 2, Decimal("200")))
        self.assertEqual(self.e.bon_commande_ajuste, self.bc)
        # 1 × 1000 + installation 500 (non livrée : quantité commandée) + 2 bornes × 200
        self.assertEqual(self.e.total_ponctuel, Decimal("1900.00"))
        self.assertEqual(self.e.total_ponctuel_devis, Decimal("2500.00"))

        f = services.preparer_solde(self.e)
        self.assertEqual(f.genre, Facture.Genre.TOTALE)
        self.assertEqual(f.total_ht, Decimal("1900.00"))
        self.assertIn(self.bc.numero, f.mentions)
        self.assertIn(bl.numero, f.mentions)
        self.assertEqual(sorted(f.lignes.values_list("quantite", flat=True)), [1, 1, 2])

    def test_ligne_realisee_a_zero_disparait_du_solde(self):
        LigneBonCommande.objects.filter(bon_commande=self.bc, libelle="Installation").update(
            quantite_realisee=0)
        f = services.preparer_solde(self.e)
        self.assertEqual(f.total_ht, Decimal("2000.00"))
        self.assertFalse(f.lignes.filter(libelle__startswith="Installation").exists())

    def test_acompte_reste_calcule_sur_le_devis(self):
        LigneBonCommande.objects.filter(bon_commande=self.bc, libelle="Installation").update(
            quantite_realisee=3)
        a = services.preparer_acompte(self.e, 10)
        self.assertEqual(a.total_ht, Decimal("250.00"))
        self.assertEqual(self.e.total_ponctuel, Decimal("3500.00"))

    def test_fiche_bc_affiche_le_realise(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser("admin", "a@exemple.fr", "x"))
        LigneBonCommande.objects.filter(bon_commande=self.bc, libelle="Installation").update(
            quantite_realisee=2)
        page = self.client.get(f"/commandes/{self.bc.pk}/")
        self.assertContains(page, "Réalisé")
        self.assertContains(page, "repris par la facture de solde")
