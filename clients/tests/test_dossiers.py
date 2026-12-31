from io import StringIO
from unittest import mock
from urllib.error import HTTPError

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from clients.models import Client
from fichiers.kdrive import KDriveStorage


@override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                   KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="Commun", CLIENTS_SOUS_DOSSIERS=[])
class DossiersTests(TestCase):
    def passer(self, *options):
        with mock.patch.object(KDriveStorage, "_requete") as requete:
            call_command("clients_dossiers", *options, stdout=StringIO())
        return [(a.args[0], a.args[1]) for a in requete.call_args_list]

    def test_dossier_cree_une_seule_fois(self):
        c = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        self.assertEqual(self.passer(), [
            ("MKCOL", "Commun"), ("MKCOL", "Commun/EXEMPLE"), ("MKCOL", "Commun/EXEMPLE/CLIENTS"),
            ("MKCOL", f"Commun/EXEMPLE/CLIENTS/{c.code_client}")])
        self.assertEqual(self.passer(), [])

    def test_panne_retentee_au_passage_suivant(self):
        c = Client.objects.create(nom="Ferme", statut="client")
        with mock.patch.object(KDriveStorage, "_requete", side_effect=TimeoutError("délai")):
            with self.assertRaisesRegex(CommandError, "kDrive : délai"):
                call_command("clients_dossiers", stdout=StringIO())
        c.refresh_from_db()
        self.assertTrue(c.dossier_a_creer)
        self.assertEqual(len(self.passer()), 4)

    def test_clients_existants_sur_demande(self):
        Client.objects.create(nom="Ancien", statut="client")
        Client.objects.update(dossier_a_creer=False)
        self.assertEqual(self.passer(), [])
        self.assertEqual(len(self.passer("--existants")), 4)

    def test_dossier_seulement_au_statut_client(self):
        c = Client.objects.create(nom="DURAND Marie", categorie="particulier", statut="ancien")
        for statut in ("suspect", "prospect"):
            Client.objects.create(nom=f"Ferme {statut}", statut=statut)
        self.assertEqual(self.passer(), [])
        self.assertEqual(self.passer("--existants"), [])
        c.statut = "client"
        c.save()
        self.assertEqual(self.passer()[-1], ("MKCOL", f"Commun/EXEMPLE/CLIENTS/{c.code_client}"))
        self.assertEqual(self.passer(), [])

    @override_settings(SERVEUR_FICHIERS="local")
    def test_rien_sans_serveur_de_fichiers(self):
        c = Client.objects.create(nom="Ferme", statut="client")
        self.assertEqual(self.passer(), [])
        c.refresh_from_db()
        self.assertTrue(c.dossier_a_creer)  # créé le jour où un serveur est branché

    @override_settings(CLIENTS_SOUS_DOSSIERS=["Contrats", "Fichiers transmis par le client"])
    def test_sous_dossiers(self):
        c = Client.objects.create(nom="Ferme", statut="client")
        base = f"Commun/EXEMPLE/CLIENTS/{c.code_client}"
        attendu = [("MKCOL", base), ("MKCOL", f"{base}/Contrats"), ("MKCOL", f"{base}/Fichiers transmis par le client")]
        self.assertEqual(self.passer()[-3:], attendu)
        self.assertEqual(self.passer(), [])
        # Client qui a déjà son dossier : --existants complète les sous-dossiers.
        self.assertEqual(self.passer("--existants")[-3:], attendu)

    @override_settings(CLIENTS_SOUS_DOSSIERS=["Contrats"])
    def test_sous_dossier_deja_la(self):
        Client.objects.create(nom="Ferme", statut="client")
        existe = HTTPError("", 405, "existe déjà", {}, None)
        with mock.patch.object(KDriveStorage, "_requete", side_effect=existe):
            call_command("clients_dossiers", stdout=StringIO())
        self.assertFalse(Client.objects.get().dossier_a_creer)
