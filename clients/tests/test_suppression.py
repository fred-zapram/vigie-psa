"""Clients archivés : liste par défaut, suppression définitive, pièces jamais emportées."""
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db.models import ProtectedError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from catalogue.models import Article
from clients.models import Client, Contact, Contrat, Note, Site
from commandes.models import BonCommande, LigneBonCommande
from commercial.models import Etape, LigneProposition, Opportunite, Proposition


def devis(client, article=None):
    o = Opportunite.objects.create(client=client, intitule="Réseau",
                                   etape=Etape.objects.filter(nature="en_cours").first())
    p = Proposition.objects.create(opportunite=o)
    LigneProposition.objects.create(proposition=p, article=article, libelle="Switch 24 ports",
                                    quantite=2, prix_unitaire=Decimal("320"))
    return p


class ListeClientsTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", is_staff=True)
        self.client.force_login(self.camille)
        Client.objects.create(nom="Menuiserie Duval", statut="client")
        Client.objects.create(nom="Garage Rhône", statut="prospect")
        Client.objects.create(nom="Transports Benoît", statut="archive")

    def test_tous_les_clients_sans_les_archives(self):
        r = self.client.get("/clients/")
        self.assertContains(r, "Menuiserie Duval")
        self.assertContains(r, "Garage Rhône")
        self.assertNotContains(r, "Transports Benoît")
        onglets = {libelle: n for _cle, libelle, n in r.context["onglets"]}
        self.assertEqual(onglets["Tous les clients"], 2)
        self.assertEqual(onglets["Archivés"], 1)
        self.assertNotContains(r, "Supprimer définitivement")

    def test_onglet_archives_et_mode_modifier(self):
        r = self.client.get("/clients/?statut=archive")
        self.assertContains(r, "Transports Benoît")
        self.assertNotContains(r, "Menuiserie Duval")
        self.assertContains(r, "modifier=1")
        self.assertNotContains(r, 'name="client"')
        r = self.client.get("/clients/?statut=archive&modifier=1")
        self.assertContains(r, 'name="client"')
        self.assertContains(r, "Supprimer définitivement")
        # Le mode Modifier n'existe que pour les archivés.
        r = self.client.get("/clients/?statut=client&modifier=1")
        self.assertNotContains(r, 'name="client"')


    def test_ancien_client_reste_visible(self):
        Client.objects.create(nom="Boulangerie Petit", statut="ancien")
        r = self.client.get("/clients/")
        self.assertContains(r, "Boulangerie Petit")
        onglets = {libelle: n for _cle, libelle, n in r.context["onglets"]}
        self.assertEqual((onglets["Tous les clients"], onglets["Ancien client"], onglets["Archivés"]), (3, 1, 1))
        r = self.client.get("/clients/?statut=ancien&modifier=1")
        self.assertContains(r, "Boulangerie Petit")
        self.assertNotContains(r, "Transports Benoît")
        self.assertNotContains(r, "Supprimer définitivement")

    def test_un_ancien_client_n_est_pas_supprimable(self):
        c = Client.objects.create(nom="Boulangerie Petit", statut="ancien")
        self.client.post("/clients/supprimer/", {"client": [c.pk]})
        self.assertTrue(Client.objects.filter(pk=c.pk).exists())

    def test_affaire_gagnee_ancien_client_redevient_client(self):
        c = Client.objects.create(nom="Boulangerie Petit", statut="ancien")
        devis(c).opportunite.changer_etape(Etape.objects.filter(nature="gagnee").first())
        c.refresh_from_db()
        self.assertEqual(c.statut, "client")


class MigrationStatutArchiveTests(TransactionTestCase):
    avant, apres = [("clients", "0018_grille_particuliers_entreprises")], [("clients", "0019_statut_archive")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_les_anciens_clients_deviennent_archives(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.avant)
        Avant = executor.loader.project_state(self.avant).apps.get_model("clients", "Client")
        ancien = Avant.objects.create(nom="Transports Benoît", statut="ancien", code="TB", code_client="CU2601-0001").pk
        prospect = Avant.objects.create(nom="Garage Rhône", statut="prospect", code="GR", code_client="CU2601-0002").pk
        executor = MigrationExecutor(connection)
        executor.migrate(self.apres)
        Apres = executor.loader.project_state(self.apres).apps.get_model("clients", "Client")
        self.assertEqual(Apres.objects.get(pk=ancien).statut, "archive")
        self.assertEqual(Apres.objects.get(pk=prospect).statut, "prospect")


class SuppressionClientsTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", is_staff=True)
        self.client.force_login(self.camille)

    def archive(self, nom):
        return Client.objects.create(nom=nom, statut="archive")

    def test_suppression_groupee_des_archives_sans_pieces(self):
        a, b = self.archive("Transports Benoît"), self.archive("Boulangerie des Halles")
        Site.objects.create(client=a, commune="Crest")
        Note.objects.create(client=a, date=date(2025, 3, 1), texte="Cessation d'activité")
        seul = Contact.objects.create(nom="Benoît")
        seul.clients.add(a)
        partage = Contact.objects.create(nom="Comptable")
        partage.clients.add(a, b)
        actif = Client.objects.create(nom="Menuiserie Duval", statut="client")
        r = self.client.post("/clients/supprimer/", {"client": [a.pk, actif.pk],
                                                     "suivant": "/clients/?statut=archive&modifier=1"})
        self.assertRedirects(r, "/clients/?statut=archive&modifier=1", fetch_redirect_response=False)
        self.assertFalse(Client.objects.filter(pk=a.pk).exists())
        self.assertFalse(Site.objects.filter(commune="Crest").exists())
        # Le contact qui ne suivait que ce client part avec lui ; celui d'un autre client reste.
        self.assertFalse(Contact.objects.filter(pk=seul.pk).exists())
        self.assertEqual(list(partage.clients.all()), [b])
        # Un client non archivé n'est jamais supprimé par cet écran.
        self.assertTrue(Client.objects.filter(pk=actif.pk).exists())

    def test_get_refuse(self):
        self.assertEqual(self.client.get("/clients/supprimer/").status_code, 405)

    def test_client_avec_devis_ou_contrat_garde(self):
        avec_devis, avec_contrat = self.archive("Cabinet Martin"), self.archive("Garage Rhône")
        p = devis(avec_devis)
        Contrat.objects.create(client=avec_contrat, type="maintenance", debut=date(2024, 1, 1))
        r = self.client.post("/clients/supprimer/", {"client": [avec_devis.pk, avec_contrat.pk]}, follow=True)
        self.assertContains(r, "1 devis")
        self.assertContains(r, "1 contrat")
        self.assertEqual(Client.objects.count(), 2)
        self.assertTrue(Proposition.objects.filter(pk=p.pk).exists())
        self.assertEqual(Contrat.objects.count(), 1)

    def test_aucune_suppression_n_emporte_devis_ni_contrats(self):
        # Même hors de l'écran (administration, script), devis et contrats bloquent la suppression.
        c = self.archive("Cabinet Martin")
        devis(c)
        with self.assertRaises(ProtectedError):
            c.delete()
        with self.assertRaises(ProtectedError), transaction.atomic():
            Client.objects.filter(pk=c.pk).delete()
        self.assertEqual(Proposition.objects.count(), 1)
        d = self.archive("Garage Rhône")
        Contrat.objects.create(client=d, type="regie", debut=date(2024, 1, 1))
        with self.assertRaises(ProtectedError):
            d.delete()
        self.assertEqual(Contrat.objects.count(), 1)

    def test_bon_de_commande_protege(self):
        c = self.archive("Cabinet Martin")
        BonCommande.objects.create(client=c)
        self.assertEqual(c.pieces_liees(), ["1 bon de commande"])
        with self.assertRaises(ProtectedError):
            c.delete()


class SuppressionArticleTests(TestCase):
    def test_devis_et_commandes_gardent_leurs_lignes(self):
        client = Client.objects.create(nom="Menuiserie Duval", statut="client")
        article = Article.objects.create(libelle="Switch 24 ports", prix_vente_ht=Decimal("320"))
        p = devis(client, article)
        bc = BonCommande.objects.create(client=client)
        LigneBonCommande.objects.create(bon_commande=bc, article=article, libelle="Switch 24 ports",
                                        quantite=2, prix_unitaire=Decimal("320"))
        article.delete()
        ligne = p.lignes.get()
        self.assertIsNone(ligne.article)
        self.assertEqual((ligne.libelle, ligne.quantite, ligne.prix_unitaire),
                         ("Switch 24 ports", Decimal("2"), Decimal("320")))
        self.assertEqual(p.total_ponctuel, Decimal("640"))
        lbc = bc.lignes.get()
        self.assertIsNone(lbc.article)
        self.assertEqual(lbc.libelle, "Switch 24 ports")
