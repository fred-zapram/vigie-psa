"""Tickets déposés par le client (portail, mail) : bandeau « À qualifier » sur la fiche, repère et tête
de liste dans les tickets ; liste par défaut = tous les tickets ouverts."""
from django.contrib.auth.models import User
from django.test import TestCase

from clients.models import Contact
from support import services
from support.models import Categorie, Ticket

from .outils import donnees


class QualificationTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)
        self.reseau = Categorie.objects.create(nom="Réseau")

    def portail(self, **champs):
        return services.creer_ticket(sujet="Wi-Fi coupé", canal=Ticket.Canal.PORTAIL, notifier=False, **champs)

    def test_ticket_du_portail_ou_du_mail_a_qualifier(self):
        self.assertTrue(self.portail(client=self.pro, demandeur=self.sophie).a_qualifier)
        self.assertTrue(services.creer_ticket(sujet="x", canal=Ticket.Canal.MAIL, notifier=False).a_qualifier)
        self.assertFalse(services.creer_ticket(sujet="x", canal=Ticket.Canal.TELEPHONE, client=self.pro,
                                               notifier=False).a_qualifier)

    def test_bandeau_puis_qualification(self):
        t = self.portail(client=self.pro, demandeur=self.sophie)
        page = self.client.get(f"/support/{t.numero}/")
        self.assertContains(page, "Ticket à qualifier")
        self.assertContains(page, "Confirmez le client (Menuiserie Duval)")
        r = self.client.post(f"/support/{t.numero}/qualifier/", {
            "client": self.pro.pk, "demandeur": self.sophie.pk, "type": "incident", "categorie": self.reseau.pk,
            "priorite": 3, "assigne": self.camille.pk})
        self.assertRedirects(r, f"/support/{t.numero}/", fetch_redirect_response=False)
        t.refresh_from_db()
        self.assertFalse(t.a_qualifier)
        self.assertEqual((t.assigne, t.qualifie_par, t.categorie, t.priorite),
                         (self.camille, self.camille, self.reseau, 3))
        self.assertIsNotNone(t.qualifie_le)
        self.assertTrue(t.messages.filter(type="systeme", texte__startswith="Ticket qualifié").exists())
        self.assertNotContains(self.client.get(f"/support/{t.numero}/"), "Ticket à qualifier")

    def test_client_inconnu_rattache_et_demandeur_lie(self):
        inconnue = Contact.objects.create(nom="Lenoir", email="lenoir@ailleurs.fr")
        t = self.portail(demandeur=inconnue)
        self.assertContains(self.client.get(f"/support/{t.numero}/"), "Aucun client n'a été reconnu")
        self.client.post(f"/support/{t.numero}/qualifier/", {
            "client": self.part.pk, "demandeur": inconnue.pk, "type": "demande", "categorie": self.reseau.pk,
            "priorite": 2, "assigne": self.camille.pk})
        t.refresh_from_db()
        self.assertEqual((t.client, t.type, t.a_qualifier), (self.part, "demande", False))
        self.assertEqual(t.site, self.part.sites.first())
        self.assertIn(self.part, inconnue.clients.all())

    def test_qualification_incomplete_refusee(self):
        t = self.portail()
        self.client.post(f"/support/{t.numero}/qualifier/", {"type": "incident", "priorite": 2})
        t.refresh_from_db()
        self.assertTrue(t.a_qualifier)
        self.assertIsNone(t.client)

    def test_liste_par_defaut_tous_les_ouverts_nouveaux_en_tete(self):
        attente = services.creer_ticket(sujet="En attente", client=self.pro, assigne=self.camille,
                                        statut=Ticket.Statut.ATTENTE_CLIENT, priorite=4, notifier=False)
        urgent = services.creer_ticket(sujet="Urgent assigné", client=self.pro, assigne=self.camille, priorite=4,
                                       notifier=False)
        nouveau = self.portail(client=self.pro, demandeur=self.sophie, priorite=1)
        ferme = services.creer_ticket(sujet="Fini", client=self.pro, assigne=self.camille,
                                      statut=Ticket.Statut.FERME, notifier=False)
        page = self.client.get("/support/")
        lignes = [t.pk for t in page.context["page"]]
        self.assertEqual(page.context["vue"], "ouverts")
        self.assertEqual(lignes[0], nouveau.pk)  # en tête malgré sa priorité basse
        self.assertIn(attente.pk, lignes)  # les tickets en attente restent visibles
        self.assertIn(urgent.pk, lignes)
        self.assertNotIn(ferme.pk, lignes)
        self.assertContains(page, "1 ticket attend d'être qualifié ou assigné")
        self.assertContains(page, 'class="ligne-a-qualifier"')
        qualifier = self.client.get("/support/?vue=qualifier")
        self.assertEqual([t.pk for t in qualifier.context["page"]], [nouveau.pk])

    def test_ticket_sans_assigne_signale(self):
        t = services.creer_ticket(sujet="Sans assigné", client=self.pro, notifier=False)
        page = self.client.get("/support/")
        self.assertContains(page, "Non assigné")
        self.assertEqual(page.context["page"][0].pk, t.pk)

    def test_menu_en_alerte(self):
        self.portail(client=self.pro)
        self.assertContains(self.client.get("/support/"), "compte compte--alerte")
