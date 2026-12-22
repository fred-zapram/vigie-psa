"""Contrat suspendu (motif, date d'effet), prix verrouillés et précisions des lignes de contrat."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from catalogue.models import Article
from clients.models import Client, Contrat
from droits.models import GroupeAuthentik
from support.models import contrat_de_support, forfait_actif

from facturation import contrats as recurrents
from facturation import services
from facturation.models import Facture, LigneContrat, RevisionPrix

from .test_contrats import TOUTES, contrat, ligne


@override_settings(PSA_OPTIONS=TOUTES)
class ContratSuspendu(TestCase):
    def setUp(self):
        self.pro = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.c, self.cond = contrat(self.pro)  # mensuel, à échoir, depuis le 01/01/2027
        self.poste = ligne(self.cond)  # 3 × 20 €

    def relire(self):
        """Relit la ligne : les pauses du contrat sont gardées en mémoire par Django une fois lues."""
        return LigneContrat.objects.get(pk=self.poste.pk)

    def test_motif_obligatoire_et_dates(self):
        for jour, motif in ((date(2027, 2, 1), "  "), (date(2026, 12, 1), "Impayés")):
            with self.assertRaises(ValidationError):
                recurrents.suspendre_contrat(self.c, jour, motif)
        recurrents.suspendre_contrat(self.c, date(2027, 2, 1), "Impayés")
        with self.assertRaises(ValidationError):  # déjà suspendu
            recurrents.suspendre_contrat(self.c, date(2027, 3, 1), "Impayés")
        self.assertIsNone(self.c.fin)  # suspendu n'est pas clos

    def test_contrat_termine_ne_se_suspend_pas(self):
        self.c.fin = date(2027, 1, 31)
        self.c.save()
        with self.assertRaises(ValidationError):
            recurrents.suspendre_contrat(self.c, date(2027, 2, 1), "Impayés")

    def test_jours_suspendus_non_factures(self):
        recurrents.suspendre_contrat(self.c, date(2027, 2, 15), "Travaux")
        self.assertEqual(self.relire().statut(date(2027, 2, 20)), LigneContrat.Statut.SUSPENDUE)
        f = recurrents.preparer_echeance(self.cond, date(2027, 2, 1), date(2027, 2, 28))
        self.assertEqual(f.lignes.get().prix_unitaire, Decimal("10.00"))  # 14 jours sur 28
        self.assertEqual([p[0] for p in self.cond.periodes_a_facturer(date(2027, 5, 15))], [date(2027, 1, 1)])
        recurrents.reprendre_contrat(self.c, date(2027, 4, 1))
        s = self.c.suspensions.get()
        self.assertEqual((s.du, s.au, s.motif), (date(2027, 2, 15), date(2027, 3, 31), "Travaux"))
        self.assertEqual(self.relire().jours_en_service(date(2027, 4, 1), date(2027, 4, 30)), 30)

    def test_ligne_et_contrat_suspendus_ensemble_comptes_une_fois(self):
        recurrents.suspendre(self.cond, date(2027, 1, 5), self.poste.pk)
        recurrents.reprendre(self.cond, date(2027, 1, 16), self.poste.pk)  # ligne : du 5 au 15
        recurrents.suspendre_contrat(self.c, date(2027, 1, 11), "Travaux")
        recurrents.reprendre_contrat(self.c, date(2027, 1, 21))  # contrat : du 11 au 20
        self.assertEqual(self.relire().jours_en_service(date(2027, 1, 1), date(2027, 1, 31)), 31 - 16)

    def test_reprise_avant_l_effet_annule_la_suspension(self):
        recurrents.suspendre_contrat(self.c, date(2027, 6, 1), "Travaux")
        self.assertIsNone(recurrents.reprendre_contrat(self.c, date(2027, 5, 1)))
        self.assertFalse(self.c.suspensions.exists())
        with self.assertRaises(ValidationError):
            recurrents.reprendre_contrat(self.c, date(2027, 5, 1))

    def test_un_contrat_suspendu_ne_couvre_plus_le_support(self):
        jour = timezone.localdate()
        for type_, trouver in ((Contrat.Type.MAINTENANCE, contrat_de_support), (Contrat.Type.HEURES, forfait_actif)):
            with self.subTest(type=type_):
                client = Client.objects.create(nom=f"Client {type_}", statut="client")
                c = Contrat.objects.create(client=client, type=type_, debut=jour - timedelta(days=30),
                                           fin=jour + timedelta(days=300), heures_incluses=10)
                self.assertEqual(trouver(client), c)
                recurrents.suspendre_contrat(c, jour, "Impayés")
                self.assertIsNone(trouver(client))
                recurrents.reprendre_contrat(c, jour)
                self.assertEqual(trouver(client), c)


@override_settings(PSA_OPTIONS=TOUTES)
class EcransContrat(TestCase):
    def setUp(self):
        self.jour = timezone.localdate()
        self.pro = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.c, self.cond = contrat(self.pro, debut=self.jour.replace(day=1))
        self.poste = ligne(self.cond)
        self.camille = User.objects.create_user("camille", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="Sales")[0].membres.add(self.camille)
        self.client.force_login(self.camille)
        self.url = f"/facturation/contrats/{self.c.pk}/"

    def enregistrer(self, **ligne_):
        donnees = {"periodicite": "1", "terme": "echoir", "taux_tva": "FR_200", "delai_paiement": "30",
                   "engagement_mois": "0", "preavis_mois": "1", "facturer": "on",
                   "lignes-TOTAL_FORMS": "1", "lignes-INITIAL_FORMS": "1", "lignes-0-id": self.poste.pk,
                   "lignes-0-conditions": self.cond.pk, "lignes-0-libelle": "Supervision poste",
                   "lignes-0-quantite": "3", "lignes-0-prix_mensuel": "20", "lignes-0-remise": "0"}
        donnees.update({f"lignes-0-{k}": v for k, v in ligne_.items()})
        r = self.client.post(self.url, donnees)
        self.poste.refresh_from_db()
        return r

    # --- État ---

    def test_suspendre_puis_reprendre_depuis_l_ecran(self):
        etat = f"/contrats/{self.c.pk}/etat/"
        r = self.client.post(etat, {"action": "suspendre", "date": self.jour, "motif": ""}, follow=True)
        self.assertContains(r, "Indiquer pourquoi le contrat est suspendu.")
        r = self.client.post(etat, {"action": "suspendre", "date": self.jour, "motif": "Impayés"}, follow=True)
        self.assertContains(r, "Impayés")
        self.assertEqual(self.c.suspensions.get().cree_par, self.camille)
        liste = self.client.get("/contrats/?vue=suspendus")
        self.assertContains(liste, "Infogérance")
        self.assertContains(liste, "Suspendu")
        self.assertContains(self.client.get(self.url), "Remettre en service")
        self.client.post(etat, {"action": "reprendre", "date": self.jour})
        self.assertNotContains(self.client.get("/contrats/?vue=suspendus"), "Infogérance")

    def test_signale_les_echeances_deja_preparees(self):
        f = recurrents.generer_echeances(self.jour)[0][0]
        r = self.client.post(f"/contrats/{self.c.pk}/etat/", {"action": "suspendre", "date": self.jour,
                                                              "motif": "Impayés"}, follow=True)
        self.assertContains(r, f.reference)

    @override_settings(PSA_OPTIONS=frozenset())
    def test_suspension_sans_option_de_facturation(self):
        self.client.post(f"/contrats/{self.c.pk}/etat/", {"action": "suspendre", "date": self.jour, "motif": "Travaux"})
        self.assertTrue(self.c.suspensions.exists())
        self.assertContains(self.client.get(f"/contrats/{self.c.pk}/"), "Travaux")

    # --- Prix verrouillé ---

    def test_prix_verrouille(self):
        r = self.enregistrer(prix_mensuel="25")
        self.assertContains(r, "Prix verrouillé")
        self.assertEqual(self.poste.prix_mensuel, Decimal("20.00"))
        self.assertFalse(RevisionPrix.objects.exists())

    def test_reviser_le_prix_cadenas_ouvert(self):
        r = self.enregistrer(prix_mensuel="25", prix_libre="on")
        self.assertEqual(r.status_code, 302)
        revision = RevisionPrix.objects.get()
        self.assertEqual((revision.ancien, revision.nouveau, revision.par),
                         (Decimal("20.00"), Decimal("25.00"), self.camille))
        self.assertContains(self.client.get(self.url), "Prix revu le")

    def test_le_reste_se_modifie_sans_toucher_au_prix(self):
        self.assertEqual(self.enregistrer(quantite="4", description="Rapport mensuel.").status_code, 302)
        self.assertEqual((self.poste.quantite, self.poste.prix_mensuel, self.poste.description),
                         (4, Decimal("20.00"), "Rapport mensuel."))
        self.assertFalse(RevisionPrix.objects.exists())

    def test_changer_le_tarif_du_catalogue_ne_change_pas_le_contrat(self):
        article = Article.objects.create(libelle="Supervision poste", type="service", recurrent=True, prix_vente_ht=20)
        LigneContrat.objects.filter(pk=self.poste.pk).update(article=article)
        article.prix_vente_ht = 30
        article.save()
        self.assertEqual(self.enregistrer(article=article.pk, prix_mensuel="").status_code, 302)
        self.assertEqual(self.poste.prix_mensuel, Decimal("20.00"))

    def test_quantite_entiere(self):
        article = Article.objects.create(libelle="Pare-feu loué", type="produit", recurrent=True, prix_vente_ht=20)
        r = self.enregistrer(article=article.pk, quantite="1.5")
        self.assertContains(r, "unités entières")

    # --- Précisions ---

    def test_precisions_jusqu_a_la_facture_et_l_avoir(self):
        LigneContrat.objects.filter(pk=self.poste.pk).update(description="Jours ouvrés.\nRapport mensuel.")
        f = recurrents.generer_echeances(self.jour)[0][0]
        self.assertEqual(f.lignes.get().description, "Jours ouvrés.\nRapport mensuel.")
        self.assertContains(self.client.get(f"/facturation/factures/{f.pk}/"), "Rapport mensuel.")
        f.statut, f.numero = Facture.Statut.EMISE, "F-2027-001"
        f.save()
        self.assertEqual(services.preparer_avoir(f).lignes.get().description, "Jours ouvrés.\nRapport mensuel.")
