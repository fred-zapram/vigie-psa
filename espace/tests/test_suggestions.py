"""Recherche pendant la frappe : clients, contacts du client, affaires, articles."""
from django.contrib.auth.models import User
from django.test import TestCase

from catalogue.models import Article
from clients.models import Client, Contact
from commercial.models import Etape, Opportunite, Prestation
from droits.models import GroupeAuthentik
from espace.forms import OpportuniteForm


class Suggestions(TestCase):
    def setUp(self):
        camille = User.objects.create_user("camille", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="Sales")[0].membres.add(camille)
        self.client.force_login(camille)
        self.duval = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.garage = Client.objects.create(nom="Garage Duval et Fils", statut="prospect")
        self.sophie = Contact.objects.create(nom="Duval", prenom="Sophie", email="sophie@duval.fr")
        self.sophie.clients.add(self.duval)
        self.luc = Contact.objects.create(nom="Perrin", prenom="Luc")
        self.luc.clients.add(self.garage)

    def textes(self, adresse):
        return [r["texte"] for r in self.client.get(f"/suggestions/{adresse}").json()["resultats"]]

    def test_clients_chaque_mot_compte_et_le_debut_passe_devant(self):
        self.assertEqual(self.textes("clients/?q=duval"), ["Garage Duval et Fils", "Menuiserie Duval"])
        self.assertEqual(self.textes("clients/?q=duval men"), ["Menuiserie Duval"])
        Client.objects.create(nom="Duval Conseil")
        self.assertEqual(self.textes("clients/?q=duval")[0], "Duval Conseil")

    def test_client_archive_absent(self):
        Client.objects.filter(pk=self.garage.pk).update(statut="archive")
        self.assertEqual(self.textes("clients/?q=garage"), [])

    def test_contacts_du_client_choisi_seulement(self):
        self.assertEqual(self.textes("contacts/?q="), [])  # pas de client : rien à proposer
        self.assertEqual(self.textes(f"contacts/?client={self.duval.pk}"), [str(self.sophie)])
        self.assertEqual(self.textes(f"contacts/?client={self.duval.pk}&q=luc"), [])

    def test_affaires_du_client(self):
        etape = Etape.objects.filter(nature="en_cours").first()
        Opportunite.objects.create(client=self.duval, intitule="Parc Mac", etape=etape)
        self.assertEqual(self.textes(f"affaires/?client={self.duval.pk}&q=parc"), ["Parc Mac"])
        self.assertEqual(self.textes(f"affaires/?client={self.garage.pk}&q=parc"), [])

    def test_articles_actifs_et_recurrents_d_abord(self):
        Article.objects.create(libelle="Antivirus boîte", type="produit", prix_vente_ht=30)
        Article.objects.create(libelle="Antivirus géré", type="service", recurrent=True, unite="an", prix_vente_ht=24)
        Article.objects.create(libelle="Antivirus arrêté", type="produit", actif=False)
        r = self.client.get("/suggestions/articles/?q=antivirus&recurrent=1").json()["resultats"]
        self.assertEqual([a["texte"] for a in r], ["Antivirus géré", "Antivirus boîte"])
        self.assertEqual((r[0]["prix_mensuel"], r[0]["decimales"], r[1]["decimales"]), ("2.00", True, False))

    def test_catalogue_melange_prestations_et_articles(self):
        p = Prestation.objects.create(libelle="Audit réseau", prix_unitaire=650)
        a = Article.objects.create(libelle="Audit Wi-Fi", type="service")
        r = self.client.get("/suggestions/catalogue/?q=audit").json()["resultats"]
        self.assertEqual([x["id"] for x in r], [f"p{p.pk}", f"a{a.pk}"])

    def test_droits(self):
        self.assertEqual(self.client.get("/suggestions/inconnu/").status_code, 404)
        lea = User.objects.create_user("lea", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(lea)
        self.client.force_login(lea)
        self.assertEqual(self.client.get("/suggestions/affaires/").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get("/suggestions/clients/").status_code, 302)


class ContactDeLAffaire(TestCase):
    """Le formulaire n'affiche ni n'accepte les contacts des autres clients."""

    def setUp(self):
        self.duval = Client.objects.create(nom="Menuiserie Duval", statut="client")
        self.garage = Client.objects.create(nom="Garage des Alpes", statut="client")
        self.luc = Contact.objects.create(nom="Perrin", prenom="Luc")
        self.luc.clients.add(self.garage)
        self.responsable = User.objects.create_user("camille", is_staff=True)
        self.etape = Etape.objects.filter(nature="en_cours").first()

    def form(self, client, **options):
        return OpportuniteForm({"client": client.pk, "contact": self.luc.pk, "intitule": "Parc", "etape": self.etape.pk,
                                "montant_ht": "0", "montant_mensuel": "0", "responsable": self.responsable.pk}, **options)

    def test_contact_d_un_autre_client_refuse(self):
        self.assertIn("n'est pas un contact de Menuiserie Duval", self.form(self.duval).errors["contact"][0])
        self.assertNotIn("contact", self.form(self.garage).errors)

    def test_la_page_ne_liste_pas_les_contacts_des_autres(self):
        self.client.force_login(User.objects.create_superuser("admin", "a@exemple.fr", "x"))
        self.assertNotContains(self.client.get(f"/affaires/nouvelle/?client={self.duval.pk}"), "Perrin")

    def test_ancienne_affaire_modifiable(self):
        """Un contact rattaché avant ce contrôle n'empêche pas de modifier l'affaire."""
        o = Opportunite.objects.create(client=self.duval, contact=self.luc, intitule="Ancien", etape=self.etape,
                                       responsable=self.responsable)
        self.assertNotIn("contact", self.form(self.duval, instance=o).errors)
