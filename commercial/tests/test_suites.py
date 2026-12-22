"""Fin d'une affaire : motif d'un refus ou d'une perte, suites à créer d'après les lignes du devis gagné."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from catalogue.models import Article
from clients.models import Client, Contrat
from commandes.models import BonCommande
from commercial.models import Etape, LigneProposition, Opportunite, Proposition
from commercial.suites import suites_de_vente
from projets.models import Projet

MODULES = ("commercial", "commandes", "projet")


class Base(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("camille", "camille@exemple.fr", "x"))
        self.pro = Client.objects.create(nom="Garage des Alpes", statut="client")
        self.en_cours = Etape.objects.filter(nature="en_cours").first()
        self.perdue = Etape.objects.get(nature="perdue")
        self.o = Opportunite.objects.create(client=self.pro, intitule="Réseau du garage", etape=self.en_cours)
        self.prop = Proposition.objects.create(opportunite=self.o, objet="Refonte du réseau")

    def ligne(self, libelle, type_="", prix="100", recurrent=False, description=""):
        article = Article.objects.create(libelle=libelle, type=type_, prix_vente_ht=prix) if type_ else None
        return LigneProposition.objects.create(proposition=self.prop, article=article, libelle=libelle, quantite=2,
                                               prix_unitaire=Decimal(prix), recurrent=recurrent, description=description)

    def accepter(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/propositions/{self.prop.pk}/statut/", {"statut": "envoyee"})
            self.client.post(f"/propositions/{self.prop.pk}/statut/", {"statut": "acceptee"})
        self.o.refresh_from_db()

    def suites(self):
        return {s.code: s for s in suites_de_vente(self.o, MODULES)}


class Motifs(Base):
    def setUp(self):
        super().setUp()
        self.ligne("Audit")
        self.client.post(f"/propositions/{self.prop.pk}/statut/", {"statut": "envoyee"})
        self.refus = f"/propositions/{self.prop.pk}/refus/"

    def relire(self):
        self.o.refresh_from_db()
        self.prop.refresh_from_db()

    def test_refuser_demande_le_motif(self):
        r = self.client.post(f"/propositions/{self.prop.pk}/statut/", {"statut": "refusee"})
        self.assertRedirects(r, self.refus)
        self.assertContains(self.client.post(self.refus, {"motif_perte": "  "}), "Indiquer pourquoi le devis est refusé.")
        self.relire()
        self.assertEqual(self.prop.statut, "envoyee")

    def test_refus_qui_perd_l_affaire(self):
        self.client.post(self.refus, {"motif_perte": "Prix trop élevé", "suite": "perdue"})
        self.relire()
        self.assertEqual((self.prop.statut, self.prop.motif_refus), ("refusee", "Prix trop élevé"))
        self.assertEqual((self.o.etape, self.o.motif_perte), (self.perdue, "Prix trop élevé"))
        self.assertContains(self.client.get(f"/propositions/{self.prop.pk}/"), "Prix trop élevé")

    def test_refus_qui_garde_l_affaire(self):
        self.client.post(self.refus, {"motif_perte": "À revoir", "suite": "garder"})
        self.relire()
        self.assertEqual((self.prop.statut, self.o.etape.nature, self.o.motif_perte), ("refusee", "en_cours", ""))

    def test_un_brouillon_ne_se_refuse_pas(self):
        brouillon = Proposition.objects.create(opportunite=self.o)
        self.client.post(f"/propositions/{brouillon.pk}/refus/", {"motif_perte": "Prix"})
        brouillon.refresh_from_db()
        self.assertEqual(brouillon.statut, "brouillon")

    def test_reperdre_une_affaire_redemande_le_motif(self):
        self.o.motif_perte = "Ancien motif"
        self.o.save()
        r = self.client.post(f"/affaires/{self.o.pk}/etape/", {"etape": self.perdue.pk})
        self.assertRedirects(r, f"/affaires/{self.o.pk}/perdue/")

    def test_le_modele_refuse_une_perte_sans_motif(self):
        self.o.etape = self.perdue
        with self.assertRaises(ValidationError) as e:
            self.o.full_clean()
        self.assertIn("motif_perte", e.exception.message_dict)


@override_settings(PSA_OPTIONS=frozenset({"contrats_recurrents"}))
class Suites(Base):
    def test_contrat_commande_et_projet_selon_les_lignes(self):
        self.ligne("Switch 24 ports", "produit")
        self.ligne("Installation sur place", "service")
        self.ligne("Supervision", "service", "15", recurrent=True)
        self.accepter()
        self.assertEqual(list(self.suites()), ["contrat", "commande", "projet"])
        self.assertFalse(any(s.fait for s in self.suites().values()))
        page = self.client.get(f"/affaires/{self.o.pk}/")
        self.assertContains(page, "Créer le contrat pré-rempli")
        self.assertContains(page, "Créer le projet")
        # Sans le module, pas de bouton qui mènerait à une page interdite.
        self.assertEqual([s.code for s in suites_de_vente(self.o, ("commercial",))], ["contrat"])

    def test_materiel_seul(self):
        self.ligne("Switch 24 ports", "produit")
        self.accepter()
        self.assertEqual(list(self.suites()), ["commande"])

    def test_projet_deja_cree(self):
        self.ligne("Installation sur place", "service")
        self.accepter()
        p = Projet.objects.create(nom="Réseau", client=self.pro, bon_commande=BonCommande.objects.get())
        s = self.suites()["projet"]
        self.assertTrue(s.fait)
        self.assertEqual(s.url, f"/projets/{p.pk}/")

    def test_affaire_gagnee_sans_devis(self):
        self.assertEqual(self.suites(), {})
        self.o.montant_mensuel = 50
        self.assertEqual(list(self.suites()), ["contrat"])

    def test_le_contrat_cree_reprend_les_lignes_mensuelles(self):
        self.ligne("Switch 24 ports", "produit")
        self.ligne("Supervision", "service", "15", recurrent=True, description="Jours ouvrés.")
        self.accepter()
        jour = timezone.localdate()
        r = self.client.post(f"/contrats/nouveau/?opportunite={self.o.pk}", {
            "client": self.pro.pk, "type": "maintenance", "intitule": "Infogérance", "debut": jour.isoformat(),
            "fin": "", "heures_incluses": "0", "montant_ht": "", "taux_horaire_ht": ""})
        c = Contrat.objects.get()
        self.assertRedirects(r, f"/facturation/contrats/{c.pk}/")
        l = c.conditions.lignes.get()
        self.assertEqual((l.libelle, l.quantite, l.prix_mensuel, l.description),
                         ("Supervision", 2, Decimal("15"), "Jours ouvrés."))
        self.assertTrue(self.suites()["contrat"].fait)

    def test_precisions_du_devis_a_la_commande(self):
        self.ligne("Switch 24 ports", "produit", description="Fourni avec\nses rails.")
        self.accepter()
        self.assertEqual(BonCommande.objects.get().lignes.get().description, "Fourni avec\nses rails.")
        self.assertContains(self.client.get(f"/propositions/{self.prop.pk}/"), "ses rails.")
        self.assertEqual(self.client.get(f"/propositions/{self.prop.pk}/pdf/").status_code, 200)

    def test_nouvelle_version_garde_les_precisions(self):
        self.ligne("Audit", description="Deux sites.")
        self.client.post(f"/propositions/{self.prop.pk}/nouvelle-version/")
        v2 = Proposition.objects.exclude(pk=self.prop.pk).get()
        self.assertEqual(v2.lignes.get().description, "Deux sites.")
