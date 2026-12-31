"""Devis, bons de commande et factures rangés dans le dossier du client."""
import io
from decimal import Decimal
from unittest import mock

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from pypdf import PdfReader

from clients.models import Client
from commandes.models import BonCommande
from commandes.tests.test_commandes import LIGNES, devis
from commercial.models import Proposition
from envois import depot
from envois.models import DepotDocument
from fichiers.kdrive import KDriveStorage
from integrations_pennylane.models import Document


@override_settings(SERVEUR_FICHIERS="kdrive", KDRIVE_ID="123", KDRIVE_UTILISATEUR="psa@exemple.fr",
                   KDRIVE_MOT_DE_PASSE="x", KDRIVE_DOSSIER="", CLIENTS_SOUS_DOSSIERS=[])
class DepotTests(TestCase):
    def setUp(self):
        self.duval = Client.objects.create(nom="Menuiserie Duval", statut="client", dossier_a_creer=False)
        self.base = self.duval.dossier_nextcloud.rstrip("/")
        self.devis = devis(self.duval, LIGNES)

    def deposer(self, *options):
        """Passage de la tâche : {chemin: octets}."""
        with mock.patch.object(KDriveStorage, "_requete") as requete:
            call_command("clients_dossiers", *options, stdout=io.StringIO())
        return {a.args[1]: a.args[2] for a in requete.call_args_list if a.args[0] == "PUT"}

    def test_devis_depose_une_fois_envoye(self):
        self.assertEqual(self.deposer(), {})  # brouillon
        self.devis.marquer(Proposition.Statut.ENVOYEE)
        depots = self.deposer()
        self.assertEqual(list(depots), [f"{self.base}/Devis/Devis {self.devis.numero} v1.pdf"])
        self.assertTrue(next(iter(depots.values())).startswith(b"%PDF"))
        self.assertEqual(self.deposer(), {})

    def test_prospect_sans_dossier_attend(self):
        Client.objects.update(statut="prospect")
        self.devis.marquer(Proposition.Statut.ENVOYEE)
        self.assertEqual(self.deposer(), {})
        Client.objects.update(statut="client")
        self.assertEqual(len(self.deposer()), 1)

    def test_bon_depose_a_la_confirmation_puis_remplace(self):
        self.devis.marquer(Proposition.Statut.ACCEPTEE)
        bc = BonCommande.objects.get()
        chemin = f"{self.base}/Bons de commande/Bon de commande {bc.numero}.pdf"
        self.assertNotIn(chemin, self.deposer())  # encore en brouillon
        BonCommande.objects.update(notes="Marge à revoir")
        bc.lignes.update(fournisseur="TD SYNNEX")
        bc.refresh_from_db()
        bc.confirmer()
        depots = self.deposer()
        self.assertEqual(list(depots), [chemin])
        texte = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(depots[chemin])).pages)
        self.assertIn(bc.numero, texte)
        self.assertIn("Supervision", texte)
        self.assertNotIn("Marge", texte)
        self.assertNotIn("SYNNEX", texte)
        self.assertEqual(self.deposer(), {})
        bc.lignes.filter(recurrent=False).update(quantite_realisee=Decimal("4"))
        self.assertEqual(list(self.deposer()), [chemin])
        # Terminé juste après une modification : le PDF suit encore.
        bc.lignes.filter(recurrent=False).update(quantite_realisee=Decimal("5"))
        bc.statut = BonCommande.Statut.TERMINE
        bc.save()
        self.assertEqual(list(self.deposer()), [chemin])
        self.assertEqual(self.deposer(), {})

    def facture(self, pk, **champs):
        return Document.objects.create(**{
            "genre": "facture", "pennylane_id": pk, "client": self.duval, "numero": f"F-2027/{pk}",
            "date": timezone.localdate(), "statut": "upcoming", "montant_ttc": Decimal("120"), **champs})

    def pennylane(self, **kw):
        return (mock.patch("integrations.registre.actif", return_value=mock.Mock()),
                mock.patch("integrations_pennylane.services.lien_pdf", return_value="https://exemple.fr/f.pdf"),
                mock.patch("envois.services._telecharger", **kw))

    def test_factures_et_avoirs_de_pennylane(self):
        self.facture(1)
        self.facture(2, montant_ttc=Decimal("-50"))
        self.facture(3, brouillon=True)
        self.facture(4, date=timezone.localdate() - timezone.timedelta(days=400))
        a, b, c = self.pennylane(return_value=b"%PDF-1.7")
        with a, b, c:
            self.assertEqual(set(self.deposer()), {f"{self.base}/Factures/Facture F-2027-1.pdf",
                                                   f"{self.base}/Factures/Avoir F-2027-2.pdf"})
            self.assertEqual(self.deposer(), {})
            self.assertEqual(set(self.deposer("--existants")), {f"{self.base}/Factures/Facture F-2027-4.pdf"})

    def test_pennylane_muet_n_arrete_pas_les_devis(self):
        self.facture(1)
        self.devis.marquer(Proposition.Statut.ENVOYEE)
        a, b, c = self.pennylane(side_effect=TimeoutError("délai"))
        with a, b, c as telecharger, self.assertLogs("envois.depot", "ERROR"):
            self.assertEqual(len(self.deposer()), 1)
            self.deposer()
        self.assertEqual(telecharger.call_count, 1)  # nouvel essai dans une heure seulement
        DepotDocument.objects.filter(genre="facture").update(essaye_le=timezone.now() - depot.NOUVEL_ESSAI)
        a, b, c = self.pennylane(return_value=b"%PDF-1.7")
        with a, b, c:
            self.assertEqual(len(self.deposer()), 1)

    def test_serveur_en_panne_rien_n_est_perdu(self):
        self.devis.marquer(Proposition.Statut.ENVOYEE)
        with mock.patch.object(KDriveStorage, "_requete", side_effect=TimeoutError("délai")):
            with self.assertRaisesRegex(CommandError, "kDrive : délai"):
                call_command("clients_dossiers", stdout=io.StringIO())
        self.assertEqual(len(self.deposer()), 1)

    def test_documents_anterieurs_seulement_sur_demande(self):
        self.devis.marquer(Proposition.Statut.ENVOYEE)
        DepotDocument.objects.create(genre="devis", objet_id=self.devis.pk, anterieur=True)
        self.assertEqual(self.deposer(), {})
        self.assertEqual(len(self.deposer("--existants")), 1)

    def test_bouton_pdf_du_bon(self):
        from django.contrib.auth.models import User
        self.client.force_login(User.objects.create_superuser("camille"))
        self.devis.marquer(Proposition.Statut.ACCEPTEE)
        bc = BonCommande.objects.get()
        self.assertContains(self.client.get(f"/commandes/{bc.pk}/"), f"/commandes/{bc.pk}/pdf/")
        r = self.client.get(f"/commandes/{bc.pk}/pdf/")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
