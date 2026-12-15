"""Bouton Envoyer à flèche de la fiche ticket : « Envoyer et passer en <statut> » (façon Freshservice)."""
from django.test import TestCase, override_settings

from support import services
from support.models import Ticket

from .outils import donnees

S = Ticket.Statut


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EnvoiEtStatutTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.client.force_login(self.camille)
        self.t = services.creer_ticket(sujet="Imprimante", client=self.pro, demandeur=self.sophie, notifier=False)

    def choix_du_menu(self):
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertEqual(r.status_code, 200)
        return [v for v, *_ in r.context["statuts_envoi"]], r

    def test_menu_sans_nouveau_ni_statut_actuel(self):
        self.t.statut = S.ATTENTE_CLIENT
        self.t.save()
        valeurs, r = self.choix_du_menu()
        self.assertEqual(valeurs, [S.ATTENTE_TIERS, S.OUVERT, S.RESOLU, S.FERME])
        self.assertContains(r, 'name="statut" value="resolu"')
        self.assertContains(r, "Envoyer et passer en")
        self.assertNotContains(r, 'name="statut" value="attente_client"')
        # Plus de liste « Puis » à côté du bouton : le choix est dans le menu.
        self.assertNotContains(r, '<label class="discret petit" for="id_statut">')

    def test_envoyer_et_passer_en_attente_du_client(self):
        self.client.post(f"/support/{self.t.numero}/", {"texte": "Pouvez-vous redémarrer ?", "mode": "distance",
                                                       "statut": "attente_client"})
        self.t.refresh_from_db()
        self.assertEqual(self.t.statut, S.ATTENTE_CLIENT)
        self.assertTrue(self.t.messages.filter(type="reponse", texte="Pouvez-vous redémarrer ?").exists())

    def test_envoyer_seul_ne_change_pas_le_statut(self):
        self.t.statut = S.ATTENTE_TIERS
        self.t.save()
        self.client.post(f"/support/{self.t.numero}/", {"texte": "On attend le fournisseur.", "mode": "distance"})
        self.t.refresh_from_db()
        self.assertEqual(self.t.statut, S.ATTENTE_TIERS)

    def test_envoyer_seul_sur_un_nouveau_le_passe_en_cours(self):
        self.client.post(f"/support/{self.t.numero}/", {"texte": "Je regarde.", "mode": "distance"})
        self.t.refresh_from_db()
        self.assertEqual(self.t.statut, S.OUVERT)

    def test_resolu_sans_message(self):
        self.client.post(f"/support/{self.t.numero}/", {"texte": "", "mode": "distance", "statut": "resolu"})
        self.t.refresh_from_db()
        self.assertEqual(self.t.statut, S.RESOLU)

    def test_menu_en_anglais(self):
        self.client.cookies["psa_langue"] = "en-us"
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertContains(r, "Send and set as")
