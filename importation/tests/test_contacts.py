"""Import CSV de contacts rattachés à des clients existants (Réglages > Importation, onglet Contacts)."""
from django.contrib.auth.models import User
from django.test import TestCase

from clients.models import Client, Contact
from importation import moteur
from importation.models import Importation

from .test_importation import fichier


class ImportContactsTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_superuser("camille", password="x")
        self.client.force_login(self.camille)
        self.duval = Client.objects.create(nom="Menuiserie Duval", siren="123456782")
        self.martin = Client.objects.create(nom="Boulangerie Martin", reference_externe="C042")

    def envoyer(self, texte):
        r = self.client.post("/reglages/importation/", {"type": "contacts", "fichier": fichier(texte)})
        imp = Importation.objects.latest("pk")
        self.assertRedirects(r, f"/reglages/importation/{imp.pk}/")
        return imp

    def mapper(self, imp, colonnes=None, **options):
        imp.refresh_from_db()
        colonnes = colonnes if colonnes is not None else list(imp.correspondances.values())
        donnees = {f"col_{i}": c for i, c in enumerate(colonnes)}
        donnees.update({"doublons": imp.doublons, "memoriser": "1"}, **options)
        return self.client.post(f"/reglages/importation/{imp.pk}/", donnees)

    def test_onglet_et_modele(self):
        r = self.client.get("/reglages/importation/?type=contacts")
        self.assertContains(r, "Aucun client n'est créé")
        self.assertContains(r, "Client de rattachement")
        modele = self.client.get("/reglages/importation/modele/contacts.csv")
        self.assertEqual(modele["Content-Disposition"], 'attachment; filename="modele-import-contacts.csv"')
        self.assertTrue(modele.content.decode("utf-8").startswith("﻿Code client;SIREN ou SIRET du client;"))

    def test_import_de_bout_en_bout(self):
        existant = Contact.objects.create(nom="Duval", prenom="Sophie", email="sophie@duval.example", role="")
        existant.clients.add(self.duval)
        ailleurs = Contact.objects.create(nom="Roux", prenom="Léa", email="lea@cabinet.example")
        ailleurs.clients.add(self.martin)
        code_duval = self.duval.code_client
        texte = (
            "Code client;SIRET;Ancien n° client;Société;Prénom;Nom;Fonction;Email;Mobile;Contact clé;Facturation\n"
            f"{code_duval};;;;Sophie;Duval;Gérante;Sophie@Duval.example;06 00 00 00 01;oui;\n"  # mise à jour
            f";12345678200012;;;Karim;Benali;Comptable;compta@duval.example;;non;oui\n"  # par SIRET
            ";;c042;;Paul;Martin;;;;;\n"  # par ancien numéro
            ";;;boulangerie MARTIN;Julie;Martin;;julie@martin.example;;;\n"  # par nom exact
            f"{code_duval};;;;Léa;Roux;Expert-comptable;lea@cabinet.example;;;oui\n"  # connue ailleurs
            "CU9999-9999;;;Menuiserie Duval;Ana;Lopez;;;;;\n"  # code inconnu : erreur
            ";;;Garage Inconnu;Tom;Petit;;;;;\n"  # client introuvable
            f"{code_duval};;;Boulangerie Martin;Eva;Blanc;;;;;\n"  # repères contradictoires
            f"{code_duval};;;;;;;;;;\n"  # nom vide
            ";;;;Max;Noir;;max@noir.example;;;\n"  # aucun client
            f";123 456 782;;;Karim;Benali;;compta@duval.example;;;\n"  # doublon dans le fichier
        )
        imp = self.envoyer(texte)
        self.assertEqual(list(imp.correspondances.values()),
                         ["client_code", "client_siren", "client_reference", "client_nom", "prenom", "nom", "role",
                          "email", "mobile", "cle", "facturation"])
        self.assertEqual(imp.doublons, "maj")  # même e-mail chez le même client : mise à jour par défaut
        self.assertRedirects(self.mapper(imp), f"/reglages/importation/{imp.pk}/apercu/")

        r = self.client.get(f"/reglages/importation/{imp.pk}/apercu/")
        self.assertEqual({k: v for k, v in r.context["total"].items() if k != "avertissements"},
                         {"creer": 3, "completer": 0, "maj": 1, "rattacher": 1, "ignorer": 1, "erreur": 5})
        self.assertContains(r, "Aucun client avec le code « CU9999-9999 »")
        self.assertContains(r, "créez d&#x27;abord le client")
        self.assertContains(r, "Repères contradictoires")
        self.assertContains(r, "Nom du contact vide")
        self.assertContains(r, "Aucun client indiqué")
        self.assertContains(r, "même contact que la ligne 3 du fichier")
        self.assertContains(r, "existe déjà chez un autre client")
        self.assertContains(r, f"{code_duval} Menuiserie Duval")
        self.assertContains(r, "Importer 5 contacts")
        self.assertEqual(Contact.objects.count(), 2)  # l'aperçu n'écrit rien
        self.assertEqual(Client.objects.count(), 2)

        self.client.post(f"/reglages/importation/{imp.pk}/importer/")
        self.assertEqual(Client.objects.count(), 2)  # jamais de client créé
        existant.refresh_from_db()
        self.assertEqual((existant.role, existant.mobile), ("Gérante", "06 00 00 00 01"))
        karim = Contact.objects.get(email="compta@duval.example")
        self.assertEqual(list(karim.clients.all()), [self.duval])
        self.assertEqual(set(self.duval.contacts_cles.all()), {existant})
        self.assertEqual(set(self.duval.contacts_facturation.all()), {karim, ailleurs})
        self.assertEqual(set(self.martin.contacts.values_list("prenom", flat=True)), {"Léa", "Paul", "Julie"})
        ailleurs.refresh_from_db()
        self.assertEqual(set(ailleurs.clients.all()), {self.duval, self.martin})
        self.assertEqual(ailleurs.role, "Expert-comptable")
        self.assertEqual(Contact.objects.filter(email="lea@cabinet.example").count(), 1)

        imp.refresh_from_db()
        self.assertEqual(imp.rapport["compte"], {"crees": 3, "mis_a_jour": 2, "ignores": 1, "erreurs": 5})
        r = self.client.get(f"/reglages/importation/{imp.pk}/resultat/")
        self.assertContains(r, "Rattaché")
        self.assertContains(r, f"/contacts/{karim.pk}/")
        self.assertContains(r, "Voir les contacts")
        rejets = self.client.get(f"/reglages/importation/{imp.pk}/rejets.csv").content.decode("utf-8")
        self.assertIn("Garage Inconnu", rejets)

    def test_mappage_sans_colonne_client(self):
        imp = self.envoyer("Prénom;Nom;Email\nSophie;Duval;s@duval.example\n")
        r = self.mapper(imp)
        self.assertContains(r, "Choisissez au moins une colonne qui désigne le client")
        self.assertEqual(Importation.objects.get(pk=imp.pk).etat, "mappage")

    def test_nom_ambigu_et_homonyme_sans_email(self):
        Client.objects.create(nom="Menuiserie Duval")  # deuxième client du même nom
        sans_mail = Contact.objects.create(nom="Martin", prenom="Paul")
        sans_mail.clients.add(self.martin)
        imp = self.envoyer("Client;Prénom;Nom;Email;Rôle Contrat\n"
                           "Menuiserie Duval;Ana;Lopez;;\n"
                           "Boulangerie Martin;Paul;Martin;paul@martin.example;oui\n")
        self.mapper(imp, doublons="completer")
        lignes = moteur.analyser(Importation.objects.get(pk=imp.pk))
        self.assertIn("Plusieurs clients correspondent", lignes[0].erreurs[0])
        self.assertEqual((lignes[1].action, lignes[1].existant), ("completer", sans_mail))
        self.client.post(f"/reglages/importation/{imp.pk}/importer/")
        sans_mail.refresh_from_db()
        self.assertEqual(sans_mail.email, "paul@martin.example")
        self.assertEqual(list(self.martin.contacts_contrat.all()), [sans_mail])

    def test_siren_faux_ignore_avec_remarque(self):
        imp = self.envoyer("SIREN;Client;Prénom;Nom\n123 456 728;Menuiserie Duval;Ana;Lopez\n")
        self.mapper(imp)
        ligne = moteur.analyser(Importation.objects.get(pk=imp.pk))[0]
        self.assertEqual((ligne.action, ligne.client), ("creer", self.duval))  # trouvé par le nom
        self.assertIn("clé de contrôle", ligne.avertissements[0])

    def test_ignorer_les_contacts_existants(self):
        existant = Contact.objects.create(nom="Duval", prenom="Sophie", email="sophie@duval.example", role="Gérante")
        existant.clients.add(self.duval)
        imp = self.envoyer(f"Code client;Prénom;Nom;Email;Fonction\n"
                           f"{self.duval.code_client};Sophie;Duval;sophie@duval.example;Stagiaire\n")
        self.mapper(imp, doublons="ignorer")
        self.client.post(f"/reglages/importation/{imp.pk}/importer/")
        existant.refresh_from_db()
        self.assertEqual(existant.role, "Gérante")
        self.assertEqual(Contact.objects.count(), 1)
