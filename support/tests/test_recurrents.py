"""Tickets récurrents : calcul des dates, ouverture automatique, écrans."""
from datetime import date
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from support import automatismes, services
from support.models import Ticket, TicketRecurrent

from .outils import donnees, paris


def recurrent(**champs):
    r = TicketRecurrent(**{"sujet": "Changer le mot de passe Mosyle", "intervalle": 3, "unite": "mois",
                           "premier_le": date(2027, 3, 7), **champs})
    r.programmer(r.premier_le)
    r.save()
    return r


class DatesTests(TestCase):
    def test_le_31_revient_au_31(self):
        r = recurrent(intervalle=1, premier_le=date(2027, 1, 31))
        self.assertEqual([r.occurrence(n) for n in range(3)], [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)])
        self.assertEqual(r.a_partir_du(date(2027, 3, 1)), date(2027, 3, 31))

    def test_a_partir_du_pour_chaque_unite(self):
        for unite, attendu in (("jour", date(2030, 1, 2)), ("semaine", date(2030, 1, 7)),
                               ("mois", date(2030, 1, 31)), ("an", date(2031, 1, 29))):
            with self.subTest(unite):
                debut = {"jour": date(2027, 1, 1), "semaine": date(2027, 1, 4), "mois": date(2027, 1, 31),
                         "an": date(2027, 1, 29)}[unite]
                r = recurrent(unite=unite, intervalle=1, premier_le=debut)
                jour = date(2030, 1, 30) if unite == "an" else date(2030, 1, 2)
                self.assertEqual(r.a_partir_du(jour), attendu)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class OuvertureTests(TestCase):
    def setUp(self):
        self.camille, self.pro, *_ = donnees()

    def test_ouvre_a_la_date_une_seule_fois_et_previent(self):
        r = recurrent(assigne=self.camille, description="Coffre, puis Coolify.")
        self.assertEqual(automatismes.lancer(paris(2027, 3, 6, 23, 0))["recurrents"], 0)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(automatismes.lancer(paris(2027, 3, 7, 0, 10))["recurrents"], 1)
        self.assertEqual([m.to for m in mail.outbox], [["camille@exemple.fr"]])
        self.assertEqual(automatismes.lancer(paris(2027, 3, 7, 0, 25))["recurrents"], 0)
        t = Ticket.objects.get()
        self.assertEqual((t.sujet, t.description, t.assigne, t.canal, t.type, t.facturable, t.a_qualifier),
                         (r.sujet, "Coffre, puis Coolify.", self.camille, "interne", "demande", False, False))
        r.refresh_from_db()
        self.assertEqual((r.dernier_ticket, r.prochain_le), (t, date(2027, 6, 7)))

    def test_precedent_encore_ouvert_pas_de_doublon(self):
        r = recurrent()
        automatismes.lancer(paris(2027, 3, 7, 8, 0))
        self.assertEqual(automatismes.lancer(paris(2027, 6, 7, 8, 0))["recurrents"], 0)
        t = Ticket.objects.get()
        self.assertTrue(t.messages.filter(texte__contains="encore ouvert").exists())
        t.statut = "resolu"
        t.save()
        self.assertEqual(automatismes.lancer(paris(2027, 9, 7, 8, 0))["recurrents"], 1)
        r.refresh_from_db()
        self.assertEqual(r.prochain_le, date(2027, 12, 7))

    def test_arret_prolonge_un_seul_ticket(self):
        r = recurrent(unite="jour", intervalle=1)
        self.assertEqual(automatismes.lancer(paris(2027, 3, 20, 8, 0))["recurrents"], 1)
        r.refresh_from_db()
        self.assertEqual(r.prochain_le, date(2027, 3, 21))

    def test_un_echec_n_arrete_pas_les_autres(self):
        casse, bon = recurrent(sujet="A"), recurrent(sujet="B")
        vrai = services.ouvrir_ticket_recurrent

        def faux(pk, jour):
            if pk == casse.pk:
                raise RuntimeError
            return vrai(pk, jour)
        with patch.object(services, "ouvrir_ticket_recurrent", faux), self.assertLogs("support.automatismes"):
            self.assertEqual(automatismes.lancer(paris(2027, 3, 7, 8, 0))["recurrents"], 1)
        self.assertEqual(Ticket.objects.get().sujet, bon.sujet)


class EcransTests(TestCase):
    def setUp(self):
        self.camille, self.pro, *_ = donnees()
        self.client.force_login(self.camille)

    def _donnees(self, **plus):
        return {"sujet": "Vérifier la sauvegarde", "description": "", "type": "demande", "priorite": 2,
                "assigne": self.camille.pk, "intervalle": 1, "unite": "semaine",
                "premier_le": timezone.localdate().isoformat(), **plus}

    def test_creer_modifier_pause_supprimer(self):
        self.assertContains(self.client.get("/support/recurrents/"), "Aucun ticket récurrent")
        self.assertEqual(self.client.get("/support/recurrents/nouveau/").status_code, 200)
        self.assertRedirects(self.client.post("/support/recurrents/nouveau/", self._donnees()), "/support/recurrents/")
        r = TicketRecurrent.objects.get()
        self.assertEqual((r.prochain_le, r.cree_par), (timezone.localdate(), self.camille))
        self.assertContains(self.client.get("/support/recurrents/"), "Chaque semaine")
        self.client.post(f"/support/recurrents/{r.pk}/", self._donnees(intervalle=2))
        r.refresh_from_db()
        self.assertEqual(r.frequence, "toutes les 2 semaines")
        self.client.post(f"/support/recurrents/{r.pk}/activer/")
        self.assertEqual(automatismes.lancer()["recurrents"], 0)
        self.client.post(f"/support/recurrents/{r.pk}/activer/")
        self.assertEqual(automatismes.lancer()["recurrents"], 1)
        self.client.post(f"/support/recurrents/{r.pk}/supprimer/")
        self.assertFalse(TicketRecurrent.objects.exists())
        self.assertEqual(Ticket.objects.count(), 1)

    def test_modifier_le_jour_meme_ne_rouvre_pas(self):
        self.client.post("/support/recurrents/nouveau/", self._donnees())
        automatismes.lancer()
        r = TicketRecurrent.objects.get()
        self.client.post(f"/support/recurrents/{r.pk}/", self._donnees(sujet="Autre"))
        r.refresh_from_db()
        self.assertGreater(r.prochain_le, timezone.localdate())

    def test_intervalle_nul_refuse(self):
        r = self.client.post("/support/recurrents/nouveau/", self._donnees(intervalle=0))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(TicketRecurrent.objects.exists())
