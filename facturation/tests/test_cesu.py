"""Client employeur CESU : tout le reste du PSA marche, mais rien ne se facture."""
from datetime import date
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from annexes.latex import _tableau_couts
from catalogue.models import Article
from clients.models import Contrat, Site
from commercial.cesu import cotisations, estimation
from commercial.models import Prestation, Proposition
from commercial.pdf import html_devis
from commercial.suites import suites_de_vente
from envois.services import message_devis
from integrations.base import ErreurConnecteur
from integrations_pennylane import services as pl
from support.models import SaisieTemps, Ticket, forfait_actif, solde_forfait_minutes
from support.tests.outils import donnees

from facturation import contrats, services
from facturation import tickets as cumul
from facturation.models import ConditionsContrat, Echeancier, Facture, LigneContrat

from .test_facturation import devis
from .test_tickets import JANVIER, tarifs, temps


def cocher(client, valeur=True):
    client.cesu = valeur
    client.save()


class Base(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        tarifs()
        self.camille.is_superuser = True
        self.camille.save()
        self.client.force_login(self.camille)


class Fiche(Base):
    def test_reserve_aux_particuliers(self):
        self.pro.cesu = True
        with self.assertRaises(ValidationError) as e:
            self.pro.full_clean()
        self.assertIn("cesu", e.exception.message_dict)

    def envoyer(self, **champs):
        return self.client.post(reverse("client_modifier", args=[self.part.pk]), {
            "categorie": "particulier", "statut": "client", "nom": self.part.nom, "code": self.part.code, **champs},
            follow=True)

    def test_case_badge_et_filtre(self):
        page = self.envoyer(cesu="on")
        self.part.refresh_from_db()
        self.assertTrue(self.part.cesu)
        self.assertContains(page, "employeur CESU, hors facturation")
        liste = self.client.get("/clients/?type=cesu")
        self.assertContains(liste, self.part.nom)
        self.assertNotContains(liste, self.pro.nom)

    def test_factures_deja_preparees_signalees(self):
        prop = devis(self.part)
        page = self.envoyer(cesu="on")
        self.assertContains(page, f"{prop.numero}-AC1")
        self.assertContains(page, "à abandonner")
        facturation = self.client.get(reverse("facturation"))
        self.assertContains(facturation, "CESU, à abandonner")
        self.assertEqual(facturation.context["montant_a_emettre"], 0)

    def test_decocher_previent(self):
        cocher(self.part)
        self.assertContains(self.envoyer(), "redevient facturable")


class DevisCesu(Base):
    def brouillon(self, **ligne):
        o = devis(self.pro).opportunite
        o.client = self.part
        o.save()
        prop = Proposition.objects.create(opportunite=o, objet="Aide")
        prop.lignes.create(libelle="Assistance à domicile", quantite=4, prix_unitaire=Decimal("35"), **ligne)
        return prop

    def test_pdf_taux_horaire_sans_tva(self):
        cocher(self.part)
        prop = self.brouillon()
        html = html_devis(prop)
        for texte in ("Heures", "Taux horaire net", "À déclarer par vos soins au CESU.", "140,00"):
            self.assertIn(texte, html)
        for texte in ("HT", "TVA", "TTC", "293 B", "Devis gratuit"):
            self.assertNotIn(texte, html)
        self.assertIn("à déclarer par vos soins au CESU", message_devis(prop)[1])
        self.assertContains(self.client.get(reverse("proposition", args=[prop.pk])), "Taux horaire net")
        self.assertContains(self.client.get(reverse("proposition_modifier", args=[prop.pk])), "Taux horaire net")

    def test_ligne_vendue_autrement_qu_a_l_heure(self):
        cocher(self.part)
        prop = self.brouillon(prestation=Prestation.objects.create(libelle="Trajet", prix_unitaire=15))
        html = html_devis(prop)
        self.assertIn("Prix unitaire", html)
        self.assertNotIn("estimation", html)
        self.assertNotIn("Taux horaire net", html)

    def test_salarie_et_estimation(self):
        cocher(self.part)
        prop = self.brouillon()
        with self.settings(DEVIS_CESU_SALARIE="Dominique Exemple"):
            html = html_devis(prop)
            self.assertNotIn("Dominique Exemple", html_devis(devis(self.pro)))
        self.assertIn("Salarié à déclarer : Dominique Exemple.", html)
        self.assertIn(settings.DEVIS_EMETTEUR["nom"], html)
        # 140 € net : brut 179,21, patronales 80,11, santé 4,84, moins 4 h x 2 €.
        self.assertEqual(estimation(prop)["ponctuel"], 116)
        self.assertIn("≈ 256", html)

    def test_estimation_conforme_au_cesu(self):
        # Exemple d'un simulateur : 20 h à 13 € net, coût total 447 €.
        self.assertEqual(260 + cotisations(260, 20), 447)
        self.assertEqual(cotisations(0, 3), 0)

    def test_presentation_figee_a_l_envoi(self):
        prop = self.brouillon()
        cocher(self.part)
        prop.refresh_from_db()
        self.assertTrue(prop.cesu)
        prop.marquer(Proposition.Statut.ENVOYEE)
        cocher(self.part, False)
        prop = Proposition.objects.get(pk=prop.pk)
        with self.captureOnCommitCallbacks(execute=True):
            prop.marquer(Proposition.Statut.ACCEPTEE)
        prop.refresh_from_db()
        self.assertTrue(prop.cesu)
        self.assertFalse(Echeancier.objects.filter(proposition=prop).exists())
        with self.assertRaisesMessage(ValidationError, "nouvelle version"):
            services.ouvrir_echeancier(prop)
        with self.assertRaisesMessage(ErreurConnecteur, "pour le CESU"):
            pl.envoyer_proposition(mock.Mock(), prop)

    def test_devis_ht_deja_envoye_ne_change_pas(self):
        prop = self.brouillon()
        prop.marquer(Proposition.Statut.ENVOYEE)
        cocher(self.part)
        prop.refresh_from_db()
        self.assertFalse(prop.cesu)
        self.assertIn("Total HT", html_devis(prop))


class ArticlesParticuliers(Base):
    def setUp(self):
        super().setUp()
        self.creer()
        self.forfait = Article.objects.get(reference="FORFAIT-DISTANCE-2H")

    def creer(self, tarif="80"):
        sortie = StringIO()
        call_command("articles_particuliers", tarif=tarif, stdout=sortie)
        return sortie.getvalue()

    def test_commande(self):
        self.assertEqual(
            list(Article.objects.filter(reference__in=["SUPPORT-CESU", "FORFAIT-DISTANCE-2H", "FORFAIT-DISTANCE-5H"])
                 .order_by("reference").values_list("reference", "prix_vente_ht", "taux_tva", "heures_distance")),
            [("FORFAIT-DISTANCE-2H", 160, 20, 2), ("FORFAIT-DISTANCE-5H", 400, 20, 5), ("SUPPORT-CESU", 80, 0, None)])
        self.assertFalse(Article.objects.filter(libelle__contains="tranche").exists())  # option éteinte
        self.assertIn("déjà là", self.creer("95"))  # relancée : rien n'est modifié
        self.forfait.refresh_from_db()
        self.assertEqual(self.forfait.prix_vente_ht, 160)
        for tarif in ("abc", "0", "NaN"):
            with self.assertRaises(CommandError):
                self.creer(tarif)

    def test_remise_sur_un_forfait(self):
        Article.objects.filter(reference__startswith="FORFAIT-DISTANCE").delete()
        call_command("articles_particuliers", tarif="80", remise=["5:10"], stdout=StringIO())
        self.assertEqual(
            list(Article.objects.filter(heures_distance__isnull=False).order_by("reference")
                 .values_list("reference", "prix_vente_ht")),
            [("FORFAIT-DISTANCE-2H", 160), ("FORFAIT-DISTANCE-5H", 360)])
        for remise in ("5", "5:100", "5:abc", "3:10"):
            with self.assertRaises(CommandError):
                call_command("articles_particuliers", tarif="80", remise=[remise], stdout=StringIO())

    def test_vendre_depuis_la_fiche(self):
        cocher(self.part)
        page = self.client.get(reverse("contrat_nouveau"), {"client": self.part.pk, "article": self.forfait.pk})
        initial = page.context["form"].initial
        self.assertEqual((initial["type"], initial["montant_ht"], initial["heures_incluses"], initial["distance_seule"]),
                         ("heures", 160, 2, True))
        self.assertTrue(initial["fin"])

    def test_devis_accepte_ouvre_un_contrat(self):
        o = devis(self.part).opportunite
        prop = Proposition.objects.create(opportunite=o, objet="Forfait")
        prop.lignes.create(article=self.forfait, libelle="Forfait", quantite=1, prix_unitaire=Decimal(160))
        prop.statut = "acceptee"
        prop.save()
        self.assertEqual([s.code for s in suites_de_vente(o, set())], ["contrat"])
        page = self.client.get(reverse("contrat_nouveau"), {"opportunite": o.pk})
        self.assertEqual(page.context["form"].initial["heures_incluses"], 2)


class TrajetCesu(Base):
    def setUp(self):
        super().setUp()
        cocher(self.part)
        self.o = devis(self.pro).opportunite
        self.o.client = self.part
        self.o.save()
        self.url = reverse("proposition_nouvelle", args=[self.o.pk])

    def lignes(self, *lignes):
        d = {"objet": "Aide", "lignes-TOTAL_FORMS": len(lignes), "lignes-INITIAL_FORMS": 0,
             "date": "2026-12-28", "validite_jours": 30, "statut": "brouillon", "acompte_pct": 0}
        for i, l in enumerate(lignes):
            d.update({f"lignes-{i}-{k}": v for k, v in {"taux_tva": "0", "remise": "0", **l}.items()})
        return self.client.post(self.url, d)

    def test_trajet_compte_a_part(self):
        r = self.lignes({"libelle": "Assistance", "quantite": 2, "prix_unitaire": 80},
                        {"libelle": "Déplacement", "quantite": 2, "prix_unitaire": 15, "deplacement": "True"})
        self.assertEqual(r.status_code, 302, r.context and (r.context["form"].errors, r.context["lignes"].errors))
        prop = self.o.propositions.order_by("-pk").first()
        e = estimation(prop)
        self.assertEqual((e["ponctuel_net"], e["ponctuel_deplacement"]), (160, 30))
        self.assertEqual(e["ponctuel"], cotisations(Decimal(160), 2))  # aucune cotisation sur les trajets
        self.assertEqual(e["ponctuel_total"], 190 + e["ponctuel"])
        html = html_devis(prop)
        self.assertIn("2 trajets", html)
        self.assertIn("indemnités kilométriques", html)
        self.assertIn("2 trajets", "".join(_tableau_couts(list(prop.lignes.all()), False, cesu=True, a_l_heure=True)))

    def test_bouton_au_prix_de_la_grille(self):
        site = self.part.sites.first() or Site.objects.create(client=self.part, nom="Domicile", commune="Die")
        with mock.patch("clients.models.Site.prix_deplacement", return_value=Decimal("15.50")):
            self.assertContains(self.client.get(self.url), 'data-prix="15.50"')
        with mock.patch("clients.models.Site.prix_deplacement", return_value=None):
            page = self.client.get(self.url)
        self.assertNotContains(page, "data-ajouter-trajet")
        self.assertContains(page, "distance à renseigner")
        self.assertTrue(site.pk)

    def test_forfait_a_distance_refuse(self):
        call_command("articles_particuliers", tarif="80", stdout=StringIO())
        a = Article.objects.get(reference="FORFAIT-DISTANCE-2H")
        r = self.lignes({"article": a.pk, "libelle": a.libelle, "quantite": 1, "prix_unitaire": 160})
        self.assertContains(r, "ne relève pas du CESU")

    @override_settings(FACTURATION_ARTICLE_TRANCHE_PARTICULIER="TEL-30")
    def test_tranche_telephone_refusee(self):
        call_command("articles_particuliers", tarif="80", stdout=StringIO())
        a = Article.objects.get(reference="TEL-30")
        self.assertContains(self.lignes({"article": a.pk, "libelle": a.libelle, "quantite": 1, "prix_unitaire": 40}),
                            "ne relève pas du CESU")


class TrancheTelephone(Base):
    def setUp(self):
        super().setUp()
        self.t = Ticket.objects.create(sujet="Boîte mail", client=self.part)

    def test_option_eteinte_rien_ne_change(self):
        call_command("articles_particuliers", tarif="80", stdout=StringIO())
        self.assertEqual(temps(self.t, 10).duree_facturee_min, 15)

    @override_settings(FACTURATION_ARTICLE_TRANCHE_PARTICULIER="TEL-30")
    def test_particulier_par_tranche_professionnel_au_quart_d_heure(self):
        call_command("articles_particuliers", tarif="80", stdout=StringIO())
        self.assertEqual(Article.objects.get(reference="TEL-30").prix_vente_ht, 40)
        self.assertEqual([temps(self.t, m).duree_facturee_min for m in (1, 30, 31)], [30, 30, 60])
        self.assertEqual(temps(self.t, 10, mode="sur_place").duree_facturee_min, 60)
        autre = Ticket.objects.create(sujet="Imprimante", client=self.pro)
        self.assertEqual(temps(autre, 10).duree_facturee_min, 15)
        SaisieTemps.objects.filter(mode="sur_place").delete()
        f = cumul.preparer_facture(self.part, date(2027, 1, 31))
        self.assertEqual(f.total_ht, 160)  # 4 tranches de 40 €
        self.assertIn("tranche de 30 min", f.mentions)
        self.assertEqual(cumul.preparer_facture(self.pro, date(2027, 1, 31)).total_ht, 15)  # 1/4 h à 60 €


class HeureSurPlaceParticulier(Base):
    OPTION = {"FACTURATION_ARTICLE_HEURE_SUR_PLACE_PARTICULIER": "HEURE-PART"}
    FIN = date(2027, 1, 31)

    def sur_place(self, client, *minutes, **champs):
        t = Ticket.objects.create(sujet="Box internet", client=client, **champs)
        for m in minutes:
            temps(t, m, mode="sur_place")
        return t

    def creer(self):
        call_command("articles_particuliers", tarif="80", sur_place_ttc="100", stdout=StringIO())

    def test_option_eteinte_meme_tarif_pour_tous(self):
        self.sur_place(self.part, 120)
        ligne = cumul.preparer_facture(self.part, self.FIN).lignes.get()
        self.assertEqual((ligne.quantite, ligne.unite), (2, "heure"))
        self.assertEqual(ligne.prix_unitaire, Article.objects.get(reference="SUPPORT-SUR-PLACE").prix_vente_ht)
        with self.assertRaisesMessage(CommandError, "HEURE_SUR_PLACE_PARTICULIER"):
            self.creer()

    @override_settings(**OPTION)
    def test_montant_rond_en_ttc_et_entreprise_au_prix_ht(self):
        self.creer()
        self.assertEqual(Article.objects.get(reference="HEURE-PART").prix_vente_ht, Decimal("83.33"))
        Article.objects.filter(reference="SUPPORT-SUR-PLACE").update(prix_vente_ht=110)
        for minutes, ttc in ((60, 100), (90, 150), (120, 200), (180, 300), (420, 700)):
            with self.subTest(minutes=minutes):
                t = self.sur_place(self.part, minutes)
                f = cumul.preparer_facture(self.part, self.FIN)
                self.assertEqual(f.total_ttc, ttc)
                self.assertIn("100,00 € TTC l'heure", f.lignes.get().libelle)
                self.assertEqual(cumul.saisies_a_facturer(self.FIN, self.part), [])
        self.sur_place(self.pro, 120)
        self.assertEqual(cumul.preparer_facture(self.pro, self.FIN).total_ht, 220)

    @override_settings(**OPTION)
    def test_taux_du_contrat_prioritaire_et_distance_inchangee(self):
        self.creer()
        contrat = Contrat.objects.create(client=self.part, type=Contrat.Type.REGIE, debut=date(2027, 1, 1),
                                         taux_horaire_ht=70)
        self.sur_place(self.part, 60, contrat=contrat)
        temps(Ticket.objects.create(sujet="Mail", client=self.part), 60)
        distance = Article.objects.get(reference="SUPPORT-DISTANCE").prix_vente_ht
        self.assertEqual(cumul.preparer_facture(self.part, self.FIN).total_ht, 70 + distance)

    @override_settings(**OPTION)
    def test_article_manquant_signale_sans_prendre_le_tarif_entreprise(self):
        self.sur_place(self.part, 60)
        with self.assertRaisesMessage(ValidationError, "HEURE-PART"):
            cumul.preparer_facture(self.part, self.FIN)
        page = self.client.get(reverse("facturation_tickets"), {"mois": "2027-01"})
        self.assertContains(page, "HEURE-PART")
        self.assertContains(page, f'href="{reverse('produits')}">Catalogue')


class Devis(Base):
    def test_accepte_sans_echeancier_ni_acompte(self):
        cocher(self.part)
        prop = devis(self.part)
        self.assertEqual(prop.statut, Proposition.Statut.ACCEPTEE)
        self.assertFalse(Echeancier.objects.exists() or Facture.objects.exists())
        with self.assertRaisesMessage(ValidationError, "employeur CESU"):
            services.ouvrir_echeancier(prop)
        self.assertContains(self.client.get(reverse("proposition", args=[prop.pk])), "ne se facture pas")
        self.assertEqual(list(self.client.get(reverse("facturation")).context["devis_a_facturer"]), [])

    def test_echeancier_ouvert_avant_la_case(self):
        e = devis(self.part).echeancier
        e.mensuel_debut = date(2026, 1, 1)
        e.save()
        cocher(self.part)
        e = Echeancier.objects.get(pk=e.pk)
        self.assertFalse(e.actif)
        self.assertEqual(e.periodes_a_facturer(), [])
        self.assertEqual(services.generer_mensualites(), [])
        for preparer in (services.preparer_acompte, lambda e: services.preparer_mensualite(
                e, date(2026, 1, 1), date(2026, 1, 31))):
            with self.assertRaisesMessage(ValidationError, "employeur CESU"):
                preparer(e)
        self.assertContains(self.client.get(reverse("echeancier", args=[e.pk])), "aucune facture ne se prépare")
        # Case décochée : les mois passés ne partent pas d'un coup.
        cocher(self.part, False)
        self.assertEqual(services.generer_mensualites(), [])


class ForfaitDistance(Base):
    def setUp(self):
        super().setUp()
        cocher(self.part)
        self.forfait = Contrat.objects.create(client=self.part, type="heures", intitule="Assistance 3 h", heures_incluses=3,
                                              debut=date(2026, 1, 1), montant_ht=Decimal("150"), distance_seule=True)

    def test_decompte_par_tranche_de_30_min_a_distance_seulement(self):
        t = Ticket.objects.create(sujet="iCloud", client=self.part)
        self.assertEqual(t.contrat, self.forfait)
        a, b = temps(t, 5), temps(t, 31)
        self.assertEqual((a.duree_facturee_min, b.duree_facturee_min), (30, 60))
        self.assertEqual(solde_forfait_minutes(self.forfait), 90)
        visite = SaisieTemps.objects.create(ticket=t, duree_reelle_min=50, mode="sur_place", date=date(2026, 1, 15))
        self.assertEqual((visite.forfait, visite.duree_facturee_min, visite.etat_facturation[0]), (None, 60, "cesu"))
        self.assertEqual(solde_forfait_minutes(self.forfait), 90)

    def test_sur_place_ne_consomme_pas_non_plus_sans_contrat_au_ticket(self):
        self.assertIsNone(forfait_actif(self.part, mode="sur_place"))
        self.assertEqual(forfait_actif(self.part, mode="distance"), self.forfait)

    def test_a_distance_sans_forfait(self):
        self.forfait.delete()
        s = temps(Ticket.objects.create(sujet="iCloud", client=self.part), 20)
        self.assertIn("non facturé", s.etat_facturation[1])

    def test_se_facture_une_fois_malgre_la_case(self):
        fiche = self.client.get(reverse("contrat_modifier", args=[self.forfait.pk]))
        self.assertContains(fiche, "à part du CESU")
        r = self.client.post(reverse("facturation_forfait", args=[self.forfait.pk]))
        f = Facture.objects.get()
        self.assertRedirects(r, reverse("facture", args=[f.pk]))
        self.assertEqual((f.genre, f.total_ht, f.total_ttc), ("forfait", Decimal("150"), Decimal("180")))
        self.assertIn("par tranche de 30 min", f.lignes.get().description)
        self.assertFalse(f.bloquee_cesu)
        self.client.post(reverse("facturation_forfait", args=[self.forfait.pk]))
        self.assertEqual(Facture.objects.count(), 1)
        self.assertEqual(self.client.get(reverse("facturation")).context["montant_a_emettre"], Decimal("150"))
        with mock.patch.object(pl, "pousser_client", side_effect=ErreurConnecteur("atteint Pennylane")):
            with self.assertRaisesMessage(ErreurConnecteur, "atteint Pennylane"):
                pl.emettre_facture(mock.Mock(), f)
        services.annuler(Facture.objects.get())
        self.assertTrue(Contrat.objects.get().forfait_a_facturer)

    def test_refus(self):
        Contrat.objects.update(montant_ht=None)
        with self.assertRaisesMessage(ValidationError, "montant HT"):
            services.preparer_forfait(self.forfait)
        Contrat.objects.update(montant_ht=150, distance_seule=False)
        with self.assertRaisesMessage(ValidationError, "à distance"):
            services.preparer_forfait(self.forfait)
        with self.assertRaises(ValidationError):
            Contrat(client=self.part, type="regie", debut=date(2026, 1, 1), distance_seule=True).full_clean()


class Contrats(Base):
    def setUp(self):
        super().setUp()
        for module in ("facturation.contrats", "facturation.models"):
            p = mock.patch(f"{module}.option_active", side_effect=lambda code: code == "contrats_recurrents")
            p.start()
            self.addCleanup(p.stop)
        self.contrat = Contrat.objects.create(client=self.part, type="maintenance", debut=date(2026, 1, 1))

    def conditions(self):
        c = contrats.ouvrir_conditions(self.contrat)
        LigneContrat.objects.create(conditions=c, libelle="Suivi", quantite=1, prix_mensuel=Decimal("20"))
        return c

    def test_la_case_arrete_les_echeances_et_ne_les_relance_pas(self):
        self.conditions()
        self.assertTrue(contrats.a_facturer(date(2026, 3, 1)))
        cocher(self.part)
        self.assertEqual(contrats.generer_echeances(date(2026, 3, 1)), ([], []))
        cocher(self.part, False)
        self.assertFalse(ConditionsContrat.objects.get().facturer)
        self.assertEqual(contrats.generer_echeances(date(2026, 3, 1)), ([], []))

    def test_nouveau_contrat(self):
        cocher(self.part)
        self.contrat.refresh_from_db()
        c = self.conditions()
        self.assertFalse(c.facturer)
        with self.assertRaisesMessage(ValidationError, "employeur CESU"):
            contrats.preparer_echeance(c, date(2026, 1, 1), date(2026, 1, 31))
        page = self.client.get(reverse("facturation_contrat", args=[self.contrat.pk]))
        self.assertContains(page, "aucune échéance ne se facture")
        self.assertTrue(page.context["form"].fields["facturer"].disabled)


class Tickets(Base):
    def ticket(self, client=None, **champs):
        return Ticket.objects.create(sujet="Imprimante", client=client or self.part, **champs)

    def test_temps_note_jamais_facture(self):
        cocher(self.part)
        t = self.ticket()
        s = temps(t, 50)
        self.assertEqual((s.cesu, s.duree_facturee_min, t.mode_facturation), (True, 60, "cesu"))
        self.assertEqual(s.etat_facturation[0], "cesu")
        self.assertEqual(cumul.resume_du_mois(JANVIER), [])
        with self.assertRaisesMessage(ValidationError, "employeur CESU"):
            cumul.preparer_facture(self.part, JANVIER)
        self.assertContains(self.client.get(reverse("ticket", args=[t.numero])), "déclare au CESU les heures faites chez lui")
        # Case décochée : le temps de la période CESU reste hors facturation, le nouveau se facture.
        cocher(self.part, False)
        self.assertEqual(cumul.saisies_a_facturer(JANVIER), [])
        nouveau = temps(Ticket.objects.get(pk=t.pk), 30)
        self.assertEqual(cumul.saisies_a_facturer(JANVIER), [nouveau])

    def test_ticket_change_de_client(self):
        cocher(self.part)
        t = self.ticket(client=self.pro)
        s = temps(t, 30)
        t = Ticket.objects.get(pk=t.pk)
        t.client = self.part
        t.save()
        s.refresh_from_db()
        self.assertTrue(s.cesu)
        t.client = self.pro
        t.save()
        s.refresh_from_db()
        self.assertFalse(s.cesu)

    def test_forfait_prepaye_encore_decompte_sans_depassement(self):
        forfait = Contrat.objects.create(client=self.part, type="heures", debut=date(2027, 1, 1), heures_incluses=1)
        cocher(self.part)
        t = self.ticket(contrat=forfait)
        s = temps(t, 90)
        self.assertEqual((s.forfait, s.hors_forfait_min, t.mode_facturation), (forfait, 30, "forfait"))
        self.assertEqual(cumul.a_facturer(s), (False, False))

    def test_les_autres_clients_se_facturent(self):
        cocher(self.part)
        temps(self.ticket(), 30)
        temps(self.ticket(client=self.pro), 30)
        factures, erreurs = cumul.preparer_tout(JANVIER)
        self.assertEqual(([f.client for f in factures], erreurs), ([self.pro], []))


class Pennylane(Base):
    def test_rien_ne_part_sauf_un_avoir(self):
        prop = devis(self.part)
        acompte = Facture.objects.get()
        cocher(self.part)
        acompte = Facture.objects.get()
        api = mock.Mock()
        self.assertTrue(acompte.bloquee_cesu)
        for appel in (lambda: pl.emettre_facture(api, acompte), lambda: pl.envoyer_proposition(api, prop)):
            prop.opportunite.client.refresh_from_db()
            with self.assertRaisesMessage(ErreurConnecteur, "employeur CESU"):
                appel()
        self.assertEqual(api.mock_calls, [])
        acompte.refresh_from_db()
        self.assertEqual(acompte.statut, Facture.Statut.A_EMETTRE)
        self.assertContains(self.client.get(reverse("facture", args=[acompte.pk])), "ne peut plus partir")
        Facture.objects.update(statut="brouillon", pennylane_id=12)
        with self.assertRaisesMessage(ErreurConnecteur, "employeur CESU"):
            pl.finaliser_facture(api, Facture.objects.get())
        # Une facture déjà émise se corrige toujours.
        Facture.objects.update(statut="emise", numero="F-1")
        avoir = services.preparer_avoir(Facture.objects.get())
        self.assertFalse(avoir.bloquee_cesu)
        with mock.patch.object(pl, "pousser_client", side_effect=ErreurConnecteur("parti")):
            with self.assertRaisesMessage(ErreurConnecteur, "parti"):
                pl.emettre_facture(api, avoir)

    def test_tache_planifiee_laisse_les_mensualites_bloquees(self):
        e = devis(self.part).echeancier
        services.preparer_mensualite(e, date(2026, 1, 1), date(2026, 1, 31))
        cocher(self.part)
        api, journal = mock.Mock(), mock.Mock()
        pl.emettre_mensualites(api, journal)
        self.assertEqual((api.mock_calls, journal.erreur.mock_calls), ([], []))
