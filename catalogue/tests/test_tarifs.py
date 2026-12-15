"""Lot 3 : tarif dégressif, devis relié au catalogue, aide à la décision interne."""
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from catalogue.models import Article, PalierTarif
from clients.models import Client
from commercial.models import Etape, LigneProposition, Opportunite, Proposition
from commandes.models import BonCommande, LigneBonCommande


class CalculTests(TestCase):
    def test_unitaire(self):
        a = Article.objects.create(libelle="Câble", prix_vente_ht=Decimal("4.50"))
        r = a.calculer_prix(3)
        self.assertEqual((r["quantite"], r["prix_unitaire"], r["total"], r["suffixe"]), (3, Decimal("4.50"),
                                                                                         Decimal("13.50"), ""))

    def test_plancher_infogerance_reseau(self):
        a = Article.objects.create(libelle="Infogérance réseau", unite="piece", mode_tarif="plancher",
                                   forfait_plancher=Decimal("150"), unites_incluses=5, prix_unite_sup=Decimal("12"))
        self.assertEqual(a.calculer_prix(3)["total"], Decimal("150.00"))  # le plancher s'applique
        r = a.calculer_prix(8)
        self.assertEqual((r["quantite"], r["prix_unitaire"], r["total"]), (8, Decimal("23.25"), Decimal("186.00")))
        self.assertIn("3 × 12", r["detail"])

    def test_total_non_divisible_passe_en_forfait(self):
        a = Article.objects.create(libelle="Infogérance", unite="piece", mode_tarif="plancher",
                                   forfait_plancher=Decimal("100"), unites_incluses=3, prix_unite_sup=Decimal("10"))
        r = a.calculer_prix(3)
        self.assertEqual((r["quantite"], r["prix_unitaire"], r["suffixe"]), (1, Decimal("100.00"), " (3 pièce)"))

    def test_table_de_correspondance_sauvegarde(self):
        a = Article.objects.create(libelle="Sauvegarde distante", unite="mois", mode_tarif="paliers_forfait",
                                   recurrent=True)
        for seuil, prix in ((1, 10), (2, 18), (5, 40)):
            PalierTarif.objects.create(article=a, seuil=seuil, prix=prix)
        self.assertEqual(a.calculer_prix(Decimal("1.5"))["total"], Decimal("18.00"))
        self.assertEqual(a.calculer_prix(5)["total"], Decimal("40.00"))
        with self.assertRaisesMessage(ValidationError, "dernier palier"):
            a.calculer_prix(6)

    def test_prix_unitaire_degressif(self):
        a = Article.objects.create(libelle="Licence", mode_tarif="paliers_unitaire")
        for seuil, prix in ((1, 10), (10, 8), (50, 6)):
            PalierTarif.objects.create(article=a, seuil=seuil, prix=prix)
        self.assertEqual(a.calculer_prix(9)["prix_unitaire"], Decimal("10.00"))
        self.assertEqual(a.calculer_prix(12)["prix_unitaire"], Decimal("8.00"))
        self.assertEqual(a.calculer_prix(60)["total"], Decimal("360.00"))


@override_settings(PSA_OPTIONS=frozenset({"achats_stock"}))
class DevisTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "a@exemple.fr", "x")
        self.client.force_login(self.admin)
        client = Client.objects.create(nom="Cabinet Alpha", statut="client")
        etape = Etape.objects.filter(nature="en_cours").first() or Etape.objects.create(nom="En cours")
        self.o = Opportunite.objects.create(client=client, intitule="Réseau", etape=etape)
        self.infog = Article.objects.create(
            libelle="Infogérance réseau", unite="piece", mode_tarif="plancher", recurrent=True,
            forfait_plancher=Decimal("150"), unites_incluses=5, prix_unite_sup=Decimal("12"))
        self.borne = Article.objects.create(libelle="Borne Wi-Fi", type="produit", prix_achat_ht=Decimal("160"),
                                            prix_vente_ht=Decimal("229"), reference_fabricant="U7-PRO")

    def poster(self, lignes):
        d = {"objet": "Réseau", "validite": "2027-01-31", "conditions": "",
             "lignes-TOTAL_FORMS": str(len(lignes)), "lignes-INITIAL_FORMS": "0"}
        for i, l in enumerate(lignes):
            for k, v in l.items():
                d[f"lignes-{i}-{k}"] = v
        return self.client.post(f"/affaires/{self.o.pk}/proposition/", d)

    def test_ligne_article_degressif_calculee_par_le_serveur(self):
        r = self.poster([{"article": self.infog.pk, "quantite": "8", "prix_unitaire": "", "remise": "0"},
                         {"article": self.borne.pk, "quantite": "2", "prix_unitaire": "", "remise": "0"}])
        prop = Proposition.objects.get(opportunite=self.o)
        self.assertRedirects(r, f"/propositions/{prop.pk}/")
        infog = prop.lignes.get(article=self.infog)
        self.assertEqual((infog.prix_unitaire, infog.recurrent, infog.libelle), (Decimal("23.25"), True,
                                                                                 "Infogérance réseau"))
        self.assertIn("Forfait 150", infog.detail_calcul)
        borne = prop.lignes.get(article=self.borne)
        self.assertEqual((borne.prix_unitaire, borne.detail_calcul, borne.marge), (Decimal("229"), "",
                                                                                    Decimal("138.00")))
        page = self.client.get(f"/propositions/{prop.pk}/")
        self.assertContains(page, "Aide à la décision")
        self.assertContains(page, "Forfait 150")

    def test_le_client_ne_voit_jamais_le_calcul(self):
        self.poster([{"article": self.infog.pk, "quantite": "8", "prix_unitaire": "", "remise": "0"}])
        prop = Proposition.objects.get(opportunite=self.o)
        from commercial.pdf import html_devis
        self.assertNotIn("Forfait 150", html_devis(prop))
        self.assertIn("Infogérance réseau", html_devis(prop))

    def test_api_prix_et_disponibilite(self):
        d = self.client.get(f"/propositions/article/{self.infog.pk}/prix/", {"quantite": "8"}).json()
        self.assertEqual((d["prix_unitaire"], d["degressif"]), ("23.25", True))
        d = self.client.get(f"/propositions/article/{self.borne.pk}/disponibilite/").json()
        self.assertEqual(d["interne"]["stock"], 0)
        self.assertEqual(d["fournisseurs"], [])

    def test_stock_ingram_masque_les_pannes(self):
        from catalogue import disponibilites
        faux = mock.Mock()
        faux.api.rechercher.return_value = ([{"reference": "4A8812", "ref_fabricant": "U7-PRO"}], 1)
        faux.api.prix_et_dispo.return_value = {"4A8812": {"stock": 42, "prix_achat": 158.0, "prix_public": 249.0,
                                                          "devise": "EUR", "erreur": ""}}
        with mock.patch("integrations.registre.actif", return_value=faux):
            d = disponibilites.disponibilites(self.borne)
        self.assertEqual(d["fournisseurs"][0]["stock"], 42)
        faux.api.rechercher.side_effect = RuntimeError("panne")
        from django.core.cache import cache
        cache.clear()
        with mock.patch("integrations.registre.actif", return_value=faux):
            d = disponibilites.disponibilites(self.borne)
        self.assertIn("panne", d["fournisseurs"][0]["erreur"])

    def test_le_bon_de_commande_reprend_l_article(self):
        self.poster([{"article": self.borne.pk, "libelle": "Borne pour l'accueil", "quantite": "1",
                      "prix_unitaire": "", "remise": "0"}])
        prop = Proposition.objects.get(opportunite=self.o)
        prop.statut = Proposition.Statut.ACCEPTEE
        with self.captureOnCommitCallbacks(execute=True):
            prop.save()
        ligne = BonCommande.objects.get(proposition=prop).lignes.get()
        self.assertEqual((ligne.article, ligne.type), (self.borne, LigneBonCommande.Type.PRODUIT))
