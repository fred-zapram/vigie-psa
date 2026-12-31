import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from clients.models import Client, Contrat
from comptes.models import Disposition
from espace import disposition
from commercial.models import Activite
from documentation.models import Documentation
from droits.models import GroupeAuthentik
from parc.models import Appareil, SourceAppareil


class FicheOngletsTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_superuser("camille", password="x")
        self.client.force_login(self.camille)
        self.c = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        self.jour = timezone.localdate()

    def page(self, onglet=""):
        r = self.client.get(f"/clients/{self.c.pk}/{onglet}")
        self.assertEqual(r.status_code, 200)
        return r

    def test_chaque_onglet_a_ses_panneaux(self):
        Contrat.objects.create(client=self.c, type="maintenance", intitule="Infogérance", debut=self.jour)
        self.assertNotContains(self.page(), "Infogérance</a>")
        self.assertContains(self.page("commercial/"), "Infogérance</a>")
        self.assertNotContains(self.page("commercial/"), 'id="parc"')
        self.assertContains(self.page("infrastructure/"), 'id="parc"')

    def test_a_surveiller(self):
        self.assertNotContains(self.page(), "À surveiller")  # rien à dire : pas de bloc vide
        Activite.objects.create(client=self.c, type="appel", objet="Rappeler Julien", echeance=self.jour - timedelta(days=1))
        Contrat.objects.create(client=self.c, type="maintenance", intitule="Infogérance", debut=self.jour - timedelta(days=300),
                               fin=self.jour + timedelta(days=30))
        Appareil.objects.create(client=self.c, nom="POSTE-1", dernier_contact=timezone.now() - timedelta(days=45))
        titres = [p["titre"] for p in self.page().context["a_surveiller"]]
        self.assertEqual(titres, ["Relance en retard", "Contrat à renouveler", "1 appareil silencieux"])

    def test_sans_module_commercial_pas_de_relance(self):
        Activite.objects.create(client=self.c, type="appel", objet="Rappeler Julien", echeance=self.jour - timedelta(days=1))
        sacha = User.objects.create_user("sacha", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(sacha)
        self.client.force_login(sacha)
        self.assertNotContains(self.page(), "Rappeler Julien")
        self.assertNotContains(self.page("commercial/"), "Rappeler Julien")

    def test_parc_supervise_ou_non(self):
        a = Appareil.objects.create(client=self.c, nom="POSTE-1")
        SourceAppareil.objects.create(appareil=a, source="datto", id_source="1")
        Appareil.objects.create(client=self.c, nom="NAS", type="serveur", saisi_a_la_main=True)
        Appareil.objects.create(client=self.c, nom="VIEUX", retire_le=timezone.now())
        r = self.page("infrastructure/")
        self.assertEqual((r.context["nb_supervises"], r.context["nb_non_supervises"]), (1, 1))
        self.assertEqual([str(x) for x in r.context["appareils"]], ["NAS", "POSTE-1"])
        self.assertContains(r, 'data-supervise="oui"', count=1)

    def test_documentation_sur_l_onglet_infrastructure(self):
        doc = Documentation.pour(self.c)
        s = doc.sections.first()
        s.contenu = "FAI : [[numéro de contrat]] {{secret:box}}"
        s.save()
        r = self.page("infrastructure/")
        self.assertContains(r, "numéro de contrat")
        self.assertContains(r, "1 secret cité")


class DispositionTests(TestCase):
    """Bouton « Organiser » : la place des blocs, propre à chaque personne."""

    def setUp(self):
        self.camille = User.objects.create_superuser("camille", password="x")
        self.client.force_login(self.camille)
        self.a = Client.objects.create(nom="Ferme A", statut="client")
        self.b = Client.objects.create(nom="Ferme B", statut="client")

    def cles(self, client):
        r = self.client.get(f"/clients/{client.pk}/")
        return [[b["cle"] for b in c] for c in r.context["colonnes"]]

    def poser(self, colonnes, onglet="ensemble"):
        return self.client.post(f"/clients/disposition/{onglet}/", {"colonnes": json.dumps(colonnes)})

    def test_vaut_pour_tous_les_clients_mais_pour_soi_seul(self):
        origine = self.cles(self.a)
        choix = [["note", "support"], ["contacts", "historique", "documents"]]
        self.assertEqual(self.poser(choix).status_code, 200)
        self.assertEqual((self.cles(self.a), self.cles(self.b)), (choix, choix))
        self.client.force_login(User.objects.create_superuser("sacha", password="x"))
        self.assertEqual(self.cles(self.a), origine)

    def test_retablir(self):
        origine = self.cles(self.a)
        self.poser([["note"], ["support", "historique", "contacts"]])
        self.client.post("/clients/disposition/ensemble/", {"retablir": "1"})
        self.assertEqual(self.cles(self.a), origine)

    def test_bloc_absent_garde_sa_place(self):
        """Ranger chez un client sans un connecteur ne perd pas la place choisie chez un autre."""
        disposition.enregistrer(self.camille, "infrastructure", [["parc", "integration-datto"], ["dossier"]])
        disposition.enregistrer(self.camille, "infrastructure", [["dossier"], ["parc"]])
        self.assertEqual(Disposition.objects.get().colonnes, [["dossier"], ["parc", "integration-datto"]])

    def test_bloc_nouveau_dans_sa_colonne_d_origine(self):
        self.poser([["support"], ["note"]])
        self.assertEqual(self.cles(self.a), [["support", "historique"], ["note", "contacts", "documents"]])

    def test_envois_refuses(self):
        for colonnes in ("x", [["a"]], [["a"], ["a"]], [[1], []], [["a" * 61], []], [[str(i) for i in range(61)], []]):
            with self.subTest(colonnes=colonnes):
                self.assertEqual(self.poser(colonnes).status_code, 400)
        self.assertEqual(self.poser([[], []], "contacts").status_code, 404)
        self.assertFalse(Disposition.objects.exists())
