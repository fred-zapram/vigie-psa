"""Réservations prises sur la page publique de Cal.diy : recherche du client, création du prospect."""
import hashlib
import hmac
import json
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from clients.models import Client, Contact, DomaineMail, Note
from commercial.models import Activite
from integrations.base import Connecteur, ErreurConnecteur
from integrations.execution import tester
from integrations.models import Integration, JournalSynchro
from integrations.registre import connecteur
from integrations.secrets import enregistrer as enregistrer_secret

SECRET = "secret-de-test"
DEBUT = datetime(2027, 2, 4, 10, 0, tzinfo=ZoneInfo("Europe/Paris"))


@override_settings(CALDIY_URL="https://cal.exemple.fr", CALDIY_WEBHOOK_SECRET=SECRET, SUPPORT_EMAIL="support@exemple.fr")
class Base(TestCase):
    def setUp(self):
        self.integration = Integration.objects.create(code="caldiy", active=True)
        self.camille = User.objects.create_user("camille", "camille@exemple.fr", "x", is_staff=True)

    def envoyer(self, evenement="BOOKING_CREATED", uid="r-1", email="sophie@duval.fr", nom="Sophie Duval",
                secret=SECRET, reponses=None, debut=DEBUT, **extra):
        corps = json.dumps({"triggerEvent": evenement, "payload": {
            "uid": uid, "type": "decouverte", "eventTitle": "Premier échange", "startTime": debut.isoformat(),
            "endTime": (debut + timedelta(minutes=30)).isoformat(), "metadata": {},
            "organizer": {"name": "Camille", "email": "Camille@exemple.fr"},
            "attendees": [{"email": email, "name": nom}], "location": "integrations:daily",
            "responses": {"name": {"label": "your_name", "value": nom}, "email": {"label": "email", "value": email},
                          "notes": {"label": "notes", "value": "Wi-Fi en panne"}, **(reponses or {})},
            **extra}}).encode()
        signature = hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()
        return self.client.post("/commandes/caldiy/webhook/", corps, content_type="application/json",
                                headers={"X-Cal-Signature-256": signature})


class ProspectTests(Base):
    def test_inconnu_professionnel(self):
        r = self.envoyer(reponses={"nom-entreprise": {"label": "Nom de l'entreprise", "value": "Menuiserie Duval"},
                                   "attendeePhoneNumber": {"label": "phone_number", "value": "+33600000000"}})
        client = Client.objects.get()
        self.assertEqual(r.json(), {"ok": True, "client": client.code_client, "cree": True})
        self.assertRegex(client.code_client, r"^CU\d{4}-0001$")
        self.assertEqual((client.nom, client.statut, client.type, client.email, client.telephone, client.responsable),
                         ("Menuiserie Duval", "prospect", "pro", "sophie@duval.fr", "+33600000000", self.camille))
        contact = client.contacts.get()
        self.assertEqual((contact.prenom, contact.nom, contact.email), ("Sophie", "Duval", "sophie@duval.fr"))
        a = client.activites.get()
        self.assertEqual((a.type, a.echeance, a.fait, a.responsable), ("rdv", DEBUT.date(), False, self.camille))
        self.assertEqual(a.objet, "Premier échange avec Sophie Duval : jeudi 4 février 2027 à 10:00")
        self.assertIn("Wi-Fi en panne", client.historique.get().texte)
        self.assertFalse(DomaineMail.objects.exists())  # n'ouvre pas l'inscription libre au portail
        self.assertEqual(JournalSynchro.objects.get().crees, 1)

    def test_inconnu_particulier(self):
        self.envoyer(email="sophie.duval@gmail.com")
        client = Client.objects.get()
        self.assertEqual((client.nom, client.type, client.categorie), ("DUVAL Sophie", "part", "particulier"))

    def test_professionnel_sans_nom_d_entreprise(self):
        self.envoyer()
        self.assertEqual(Client.objects.get().nom, "duval.fr")

    def test_rejouee_sans_doublon(self):
        self.envoyer()
        self.assertTrue(self.envoyer().json()["deja"])
        self.assertEqual((Client.objects.count(), Activite.objects.count(), Note.objects.count()), (1, 1, 1))

    def test_deuxieme_rendez_vous_du_meme_prospect(self):
        self.envoyer()
        self.envoyer(uid="r-2", email="SOPHIE@duval.fr")
        self.assertEqual((Client.objects.count(), Contact.objects.count(), Activite.objects.count()), (1, 1, 2))

    def test_client_retrouve_par_email(self):
        client = Client.objects.create(nom="Autre nom", statut="client")
        Contact.objects.create(nom="Duval", email="sophie@duval.fr").clients.add(client)
        self.assertEqual(self.envoyer().json(), {"ok": True, "client": client.code_client, "cree": False})
        client.refresh_from_db()
        self.assertEqual((client.statut, client.contacts.count(), client.activites.count()), ("client", 1, 1))

    def test_client_retrouve_par_domaine(self):
        client = Client.objects.create(nom="Autre nom", statut="client")
        domaine = DomaineMail.objects.create(client=client, domaine="duval.fr", inscription=False)
        self.envoyer()
        self.assertFalse(client.contacts.exists())  # inscription au portail fermée : l'équipe décide
        domaine.inscription = True
        domaine.save()
        self.envoyer(uid="r-2", email="paul@duval.fr", nom="Paul Duval")
        self.assertEqual(client.contacts.get().email, "paul@duval.fr")
        self.assertEqual(client.activites.count(), 2)
        self.assertEqual(Client.objects.count(), 1)

    def test_domaine_des_contacts_sans_ouvrir_le_portail(self):
        client = Client.objects.create(nom="Autre nom", statut="client", email="contact@duval.fr")
        self.envoyer()
        self.assertEqual(client.activites.count(), 1)
        self.assertFalse(client.contacts.exists())

    def test_messagerie_publique_ne_rapproche_pas(self):
        Client.objects.create(nom="MARTIN Paul", type="part", email="paul@gmail.com")
        self.envoyer(email="sophie@gmail.com")
        self.assertEqual(Client.objects.count(), 2)

    def test_nom_retrouve_mais_contact_jamais_ajoute(self):
        """L'adresse n'est pas vérifiée : se dire d'une entreprise ne doit pas donner accès à son portail."""
        client = Client.objects.create(nom="Ménuiserie DUVAL SARL", statut="client")
        self.envoyer(email="inconnu@gmail.com",
                     reponses={"entreprise": {"label": "Entreprise", "value": "menuiserie duval"}})
        self.assertEqual(client.activites.count(), 1)
        self.assertFalse(Contact.objects.exists())
        self.assertIn("à vérifier", client.historique.get().texte)

    def test_particulier_retrouve_par_nom(self):
        client = Client.objects.create(nom="DUVAL Sophie", categorie="particulier")
        self.envoyer(email="nouvelle@gmail.com")
        self.assertEqual(client.activites.count(), 1)

    def test_homonymes_non_rattaches(self):
        for _i in range(2):
            Client.objects.create(nom="DUVAL Sophie", categorie="particulier")
        self.assertTrue(self.envoyer(email="nouvelle@gmail.com").json()["cree"])

    def test_deplacement_puis_annulation(self):
        self.envoyer()
        self.envoyer("BOOKING_RESCHEDULED", uid="r-2", rescheduleUid="r-1", debut=DEBUT + timedelta(days=1))
        a = Activite.objects.get()
        self.assertEqual((a.echeance, a.fait), (DEBUT.date() + timedelta(days=1), False))
        self.assertIn("vendredi 5 février", a.objet)
        self.envoyer("BOOKING_CANCELLED", uid="r-2")
        a.refresh_from_db()
        self.assertTrue(a.fait)
        self.assertEqual(Client.objects.count(), 1)
        # une création rejouée après l'annulation ne ressuscite rien
        self.assertTrue(self.envoyer(uid="r-2").json()["deja"])

    def test_annulation_inconnue_ne_cree_rien(self):
        self.envoyer("BOOKING_CANCELLED")
        self.assertFalse(Client.objects.exists())

    def test_types_choisis(self):
        self.integration.reglages = {"types": "https://cal.exemple.fr/camille/Audit, rdv-commercial"}
        self.integration.save()
        self.assertIn("ignore", self.envoyer().json())
        self.assertFalse(Client.objects.exists())
        self.assertTrue(self.envoyer(type="audit").json()["cree"])

    def test_equipe_ignoree(self):
        self.envoyer(email="camille@exemple.fr")
        self.assertFalse(Client.objects.exists())

    def test_eteint_ne_cree_rien(self):
        Integration.objects.update(active=False)
        self.assertIn("ignore", self.envoyer().json())
        self.assertFalse(Client.objects.exists())

    def test_signature_fausse(self):
        self.assertEqual(self.envoyer(secret="faux").status_code, 403)
        self.assertFalse(Client.objects.exists())

    def test_reservation_mal_formee(self):
        self.assertEqual(self.envoyer(email="pas une adresse", nom="", organizer=None).status_code, 200)
        self.assertFalse(Client.objects.exists())


class ConnecteurTests(Base):
    def test_secret_colle_a_l_ecran_l_emporte(self):
        c = connecteur("caldiy")
        enregistrer_secret(c, c.secrets[0], "autre-secret", par=self.camille)
        self.assertEqual(self.envoyer().status_code, 403)
        self.assertEqual(self.envoyer(secret="autre-secret").status_code, 200)

    def test_ping_puis_test_de_connexion(self):
        with mock.patch.object(Connecteur, "requete", return_value=b""):
            self.assertIn("Aucune notification", tester(connecteur("caldiy"))[1])
            self.envoyer("PING")
            ok, message = tester(connecteur("caldiy"))
        self.assertTrue(ok)
        self.assertIn("cal.exemple.fr répond. Dernière notification", message)
        with mock.patch.object(Connecteur, "requete", side_effect=ErreurConnecteur("Cal.diy ne répond pas")):
            self.assertFalse(tester(connecteur("caldiy"))[0])

    def test_ecran_de_reglage(self):
        self.client.force_login(User.objects.create_superuser("admin", "a@exemple.fr", "x"))
        page = self.client.get("/reglages/integrations/caldiy/")
        self.assertContains(page, "/commandes/caldiy/webhook/")
        self.assertNotContains(page, SECRET)
