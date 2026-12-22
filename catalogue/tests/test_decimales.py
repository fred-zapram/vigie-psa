"""Quantités entières ou à virgule selon l'article, et prix ramené au mois."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from achats.forms import LigneLivraisonForm
from catalogue.models import Article
from commandes.forms import LigneBonCommandeForm
from espace.forms import LigneForm


class Decimales(TestCase):
    def setUp(self):
        self.portable = Article.objects.create(libelle="Portable 14 pouces", type="produit", prix_vente_ht=900)
        self.heure = Article.objects.create(libelle="Assistance", type="service", prix_vente_ht=70, unite="heure")

    def test_selon_le_type_sauf_choix_contraire(self):
        self.assertFalse(self.portable.quantite_decimale)
        self.assertTrue(self.heure.quantite_decimale)
        self.portable.decimales = Article.Decimales.OUI  # câble vendu au mètre
        self.heure.decimales = Article.Decimales.NON  # forfait
        self.assertTrue(self.portable.quantite_decimale)
        self.assertFalse(self.heure.quantite_decimale)

    def test_verifier_quantite(self):
        self.portable.verifier_quantite(Decimal("2.00"))
        self.heure.verifier_quantite(Decimal("1.5"))
        with self.assertRaisesMessage(ValidationError, "unités entières"):
            self.portable.verifier_quantite(Decimal("2.5"))

    def ligne_devis(self, article, quantite):
        return LigneForm({"article": article.pk, "quantite": quantite, "remise": "0"})

    def test_ligne_de_devis(self):
        f = self.ligne_devis(self.portable, "2.5")
        self.assertIn("unités entières", f.errors["quantite"][0])
        self.assertTrue(f.quantite_entiere)
        self.assertTrue(self.ligne_devis(self.portable, "2").is_valid())
        self.assertTrue(self.ligne_devis(self.heure, "2.5").is_valid())

    def test_bon_de_commande_et_livraison(self):
        for classe, champs in ((LigneBonCommandeForm, {"type": "produit", "prix_unitaire": "900", "remise": "0"}),
                               (LigneLivraisonForm, {})):
            with self.subTest(classe=classe.__name__):
                f = classe({"article": self.portable.pk, "libelle": "Portable", "quantite": "1.5", **champs})
                self.assertIn("quantite", f.errors)


class PrixAnnuel(TestCase):
    def setUp(self):
        self.licence = Article.objects.create(libelle="Licence antivirus", type="service", recurrent=True, unite="an",
                                              prix_vente_ht=Decimal("120"), prix_achat_ht=Decimal("60"))

    def test_article_annuel_chiffre_au_mois_sur_un_devis(self):
        """La ligne récurrente d'un devis est mensuelle : 120 € par an font 10 € par mois, pas 120."""
        f = LigneForm({"article": self.licence.pk, "quantite": "3", "remise": "0"})
        self.assertTrue(f.is_valid(), f.errors)
        ligne = f.save(commit=False)
        self.assertTrue(ligne.recurrent)
        self.assertEqual(ligne.prix_unitaire, Decimal("10.00"))
        self.assertEqual(ligne.marge, Decimal("15.00"))  # 3 × (10 - 5)

    def test_article_annuel_non_recurrent_inchange(self):
        self.licence.recurrent = False
        self.assertEqual(self.licence.calculer_prix(1)["prix_unitaire"], Decimal("120.00"))
