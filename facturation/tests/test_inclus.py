"""Temps d'assistance inclus par utilisateur et par mois (maintenance), dépassement facturé en fin de mois."""
from datetime import date
from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase

from clients.models import Contact, Contrat
from droits.models import GroupeAuthentik
from parc.models import UtilisateurCouvert
from support.models import SaisieTemps, Ticket
from support.tests.outils import donnees

from facturation import inclus, services
from facturation import tickets as cumul
from facturation.models import TempsInclusMois

from .test_tickets import JANVIER, SUR_PLACE, tarifs, temps

FEVRIER = date(2027, 2, 28)


class Base(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, *_ = donnees()
        tarifs()
        self.le(date(2027, 2, 2))
        self.contrat = Contrat.objects.create(
            client=self.pro, type=Contrat.Type.MAINTENANCE, debut=date(2027, 1, 1), taux_horaire_ht=Decimal("110"),
            minutes_par_utilisateur=15, utilisateurs_inclus=4, temps_inclus_depuis=date(2027, 1, 1))
        self.t = Ticket.objects.create(sujet="Messagerie", client=self.pro, contrat=self.contrat)

    def le(self, jour):
        """Fixe la date du jour."""
        if hasattr(self, "_jour"):
            self._jour.stop()
        self._jour = mock.patch("django.utils.timezone.localdate", side_effect=lambda v=None, timezone=None:
                                jour if v is None else v.date())
        self._jour.start()
        self.addCleanup(mock.patch.stopall)

    def decompte(self, fin=JANVIER):
        return inclus.decomptes(*cumul.bornes_du_mois(fin))[0]


class Regles(Base):
    def test_sous_le_temps_inclus_rien_a_facturer(self):
        s = temps(self.t, 50)  # 1 h décomptée, 1 h incluse
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        self.assertEqual(s.etat_facturation[0], "contrat")
        self.assertEqual((self.decompte()["passe"], self.decompte()["reste"]), (60, 0))

    def test_seul_le_depassement_du_cumul_est_facture(self):
        autre = Ticket.objects.create(sujet="Imprimante", client=self.pro, contrat=self.contrat)
        temps(self.t, 45, jour=5)
        temps(autre, 40, jour=8)   # 45 min : 15 incluses, 30 au-delà
        temps(self.t, 10, jour=9)  # 15 min au-delà
        f = cumul.preparer_facture(self.pro, JANVIER)
        self.assertEqual([(l.quantite, l.prix_unitaire) for l in f.lignes.all()],
                         [(Decimal("0.25"), Decimal("110")), (Decimal("0.50"), Decimal("110"))])
        self.assertIn("au-delà du temps inclus", f.lignes.first().libelle)
        self.assertIn("1 h 45 passées pour 1 h 00 incluses (4 utilisateurs × 15 min)", f.mentions)
        self.assertIn(f"{self.t.reference} 1 h 00 (05/01, 09/01)", f.mentions)
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        self.assertEqual((self.decompte()["facture"], self.decompte()["a_facturer"]), (45, 0))

    def test_saisie_tardive_et_abandon(self):
        temps(self.t, 45, jour=5)
        temps(self.t, 30, jour=6)
        f = cumul.preparer_facture(self.pro, JANVIER)
        self.assertEqual(f.total_ht, Decimal("27.50"))
        temps(self.t, 15, jour=3)  # saisie après coup : 15 min de plus, pas 30
        self.assertEqual(cumul.resume_du_mois(JANVIER)[0]["total_ht"], Decimal("27.50"))
        services.annuler(f)
        self.assertEqual(cumul.resume_du_mois(JANVIER)[0]["total_ht"], Decimal("55.00"))

    def test_pas_de_report_d_un_mois_a_l_autre(self):
        SaisieTemps.objects.create(ticket=self.t, date=date(2027, 2, 3), duree_reelle_min=75)
        self.assertEqual(cumul.resume_du_mois(FEVRIER)[0]["distance_min"], 15)

    def test_sur_place_hors_forfait_sans_toucher_au_temps_inclus(self):
        s = temps(self.t, 40, mode=SUR_PLACE, jour=4)
        SaisieTemps.objects.filter(pk=s.pk).update(frais_deplacement=Decimal("40"))
        self.assertEqual(s.etat_facturation[1], "à facturer")
        f = cumul.preparer_facture(self.pro, JANVIER)
        self.assertEqual(f.total_ht, Decimal("150.00"))  # 1 h minimum à 110 € + 40 €
        self.assertNotIn("au-delà", f.lignes.first().libelle)
        self.assertNotIn("incluses", f.mentions)
        temps(self.t, 60, jour=20)  # encore couvert en entier
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        temps(self.t, 15, jour=21)
        self.assertEqual(cumul.preparer_facture(self.pro, JANVIER).total_ht, Decimal("27.50"))

    def test_taux_du_catalogue_si_le_contrat_n_en_a_pas(self):
        Contrat.objects.filter(pk=self.contrat.pk).update(taux_horaire_ht=None)
        temps(self.t, 120)
        self.assertEqual(cumul.resume_du_mois(JANVIER)[0]["total_ht"], Decimal("60.00"))

    def test_ticket_non_facturable_geste_commercial(self):
        self.t.facturable = False
        self.t.save()
        temps(self.t, 120)
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])

    def test_sans_limite_tout_reste_inclus(self):
        Contrat.objects.filter(pk=self.contrat.pk).update(minutes_par_utilisateur=None)
        temps(self.t, 600)
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        self.assertEqual(inclus.decomptes(date(2027, 1, 1), JANVIER), [])


class Utilisateurs(Base):
    def setUp(self):
        super().setUp()
        self.contrat.utilisateurs_inclus = None
        self.contrat.save()

    def couvrir(self, n):
        for i in range(n):
            c = Contact.objects.create(nom=f"Personne {i}")
            UtilisateurCouvert.objects.create(contrat=self.contrat, contact=c)

    def test_nombre_inconnu_rien_n_est_facture_mais_signale(self):
        temps(self.t, 120)
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        self.assertIsNone(self.decompte()["inclus"])

    def test_utilisateurs_du_perimetre_sans_les_exclus(self):
        self.couvrir(3)
        UtilisateurCouvert.objects.filter(contact__nom="Personne 0").update(exclu=True)
        temps(self.t, 60)
        self.assertEqual((self.decompte()["inclus"], self.decompte()["a_facturer"]), (30, 30))

    def test_un_depart_ne_change_pas_le_mois_passe(self):
        self.couvrir(4)
        self.le(date(2027, 1, 31))
        self.assertEqual(inclus.figer(), 1)
        temps(self.t, 60)
        self.le(date(2027, 2, 10))
        UtilisateurCouvert.objects.all()[0].delete()
        inclus.figer()
        self.assertEqual(cumul.resume_du_mois(FEVRIER), [])
        self.assertEqual(list(TempsInclusMois.objects.values_list("mois", "utilisateurs")),
                         [(date(2027, 2, 1), 3), (date(2027, 1, 1), 4)])


class Reglage(Base):
    def test_activer_ne_facture_pas_les_mois_d_avant(self):
        temps(self.t, 600)
        self.contrat.temps_inclus_depuis = None
        self.contrat.save()
        self.assertEqual(self.contrat.temps_inclus_depuis, date(2027, 2, 1))
        self.assertEqual(cumul.resume_du_mois(FEVRIER), [])

    def test_reserve_a_la_maintenance(self):
        self.contrat.type = Contrat.Type.REGIE
        with self.assertRaises(ValidationError):
            self.contrat.clean()

    def test_ecrans(self):
        GroupeAuthentik.objects.get_or_create(nom="Sales")[0].membres.add(self.camille)
        self.client.force_login(self.camille)
        SaisieTemps.objects.create(ticket=self.t, date=date(2027, 2, 1), duree_reelle_min=75)
        r = self.client.get("/facturation/tickets/?mois=2027-02")
        self.assertContains(r, "Temps inclus des contrats")
        self.assertContains(r, "15 min à facturer")
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertContains(r, "1 h 15 passées à distance sur 1 h 00 incluses")
        self.assertContains(r, "15 min au-delà du temps inclus")
        self.assertContains(self.client.get(f"/contrats/{self.contrat.pk}/"), "temps inclus par utilisateur", html=False)
        f = cumul.preparer_facture(self.pro, FEVRIER)
        self.assertContains(self.client.get(f"/facturation/factures/{f.pk}/"), "dont 15 min au-delà du temps inclus")
