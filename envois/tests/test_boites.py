"""Boîtes d'envoi (partagées, personnelles, serveur) et mails des relances."""
import smtplib
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from clients.models import Client, Contact
from commercial.models import Activite, Etape, Opportunite, Piste, Proposition
from droits.models import GroupeAuthentik
from envois import boites, services
from envois.models import BoiteEnvoi, Envoi

SMTP = "django.core.mail.backends.smtp.EmailBackend"


def commercial(nom, **champs):
    u = User.objects.create_user(nom, password="x", is_staff=True, **champs)
    GroupeAuthentik.objects.get_or_create(nom="Sales")[0].membres.add(u)
    return u


def boite(adresse, proprietaire=None, personnes=(), mot_de_passe="secret-boite", **champs):
    b = BoiteEnvoi(adresse=adresse, proprietaire=proprietaire, **champs)
    b.mot_de_passe = mot_de_passe
    b.save()
    b.personnes.set(personnes)
    return b


@override_settings(ENVOIS_EMAIL="serveur@exemple.fr", ENVOIS_NOM="")
class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.camille = commercial("camille", first_name="Camille", last_name="Martin", email="camille@exemple.fr")
        self.alex = commercial("alex", first_name="Alex", last_name="Petit")
        self.client.force_login(self.camille)
        self.pro = Client.objects.create(nom="Menuiserie Duval", statut="client", email="compta@duval.fr")

    def adresses(self, user):
        return [b.adresse for b in boites.disponibles(user)]


class Droits(Base):
    def test_chacun_voit_ses_boites_et_celles_ou_il_est_autorise(self):
        boite("camille@exemple.fr", self.camille)
        boite("contact@exemple.fr", personnes=[self.camille])
        self.assertEqual(self.adresses(self.camille), ["camille@exemple.fr", "contact@exemple.fr", "serveur@exemple.fr"])
        self.assertEqual(self.adresses(self.alex), ["serveur@exemple.fr"])

    def test_boite_du_serveur_restreinte_par_une_boite_partagee(self):
        boite("serveur@exemple.fr", personnes=[self.camille], mot_de_passe="")
        self.assertEqual(self.adresses(self.camille), ["serveur@exemple.fr"])
        self.assertEqual(self.adresses(self.alex), [])

    def test_boite_personnelle_ne_retire_pas_celle_du_serveur_aux_autres(self):
        boite("serveur@exemple.fr", self.camille)
        self.assertEqual([b.cle == boites.SERVEUR for b in boites.disponibles(self.camille)], [False])
        self.assertEqual(self.adresses(self.alex), ["serveur@exemple.fr"])

    def test_reglages_reserves_aux_administrateurs(self):
        b = boite("contact@exemple.fr", personnes=[self.camille])
        for url in (reverse("boites_envoi"), reverse("boite_envoi_nouvelle"), reverse("boite_envoi", args=[b.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_boite_personnelle_d_un_collegue_introuvable(self):
        b = boite("alex@exemple.fr", self.alex)
        url = reverse("boite_perso", args=[b.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"supprimer": "1"}).status_code, 404)
        self.camille.is_superuser = True
        self.camille.save()
        self.assertEqual(self.client.get(reverse("boite_envoi", args=[b.pk])).status_code, 404)

    def test_boite_personnelle_demande_le_module_commerce(self):
        self.client.force_login(User.objects.create_user("tech", password="x", is_staff=True))
        self.assertEqual(self.client.get(reverse("boite_perso_nouvelle")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("profil")), "Ma boîte d'envoi")


class Saisie(Base):
    def test_boite_personnelle_chiffree_et_jamais_reaffichee(self):
        r = self.client.post(reverse("boite_perso_nouvelle"),
                             {"adresse": "Camille@Exemple.fr", "nom": "", "mot_de_passe": "tres-secret", "signature_format": "auto"})
        self.assertRedirects(r, reverse("profil"))
        b = BoiteEnvoi.objects.get()
        self.assertEqual((b.adresse, b.proprietaire, b.mot_de_passe), ("camille@exemple.fr", self.camille, "tres-secret"))
        self.assertNotIn("tres-secret", b.mot_de_passe_chiffre)
        self.assertNotContains(self.client.get(reverse("boite_perso", args=[b.pk])), "tres-secret")
        self.assertContains(self.client.get(reverse("profil")), "camille@exemple.fr")
        self.assertNotIn("tres-secret", repr(boites.disponibles(self.camille)))

    def test_boite_personnelle_sans_mot_de_passe_refusee(self):
        r = self.client.post(reverse("boite_perso_nouvelle"), {"adresse": "camille@exemple.fr"})
        self.assertContains(r, "obligatoire")
        self.assertFalse(BoiteEnvoi.objects.exists())

    def test_modifier_le_nom_garde_le_mot_de_passe(self):
        b = boite("camille@exemple.fr", self.camille)
        self.client.post(reverse("boite_perso", args=[b.pk]), {"adresse": "camille@exemple.fr", "nom": "Camille", "signature_format": "auto"})
        b.refresh_from_db()
        self.assertEqual((b.nom, b.mot_de_passe), ("Camille", "secret-boite"))

    def test_boite_partagee_personnes_doublon_et_effacement(self):
        self.camille.is_superuser = True
        self.camille.save()
        url = reverse("boite_envoi_nouvelle")
        donnees = {"adresse": "contact@exemple.fr", "mot_de_passe": "s", "personnes": [self.alex.pk], "signature_format": "auto"}
        self.assertContains(self.client.post(url, {**donnees, "personnes": []}), "obligatoire")
        self.assertRedirects(self.client.post(url, donnees), reverse("boites_envoi"))
        b = BoiteEnvoi.objects.get()
        self.assertEqual((b.proprietaire, list(b.personnes.all())), (None, [self.alex]))
        self.assertContains(self.client.post(url, donnees), "déjà enregistrée")
        self.client.post(reverse("boite_envoi", args=[b.pk]),
                         {"adresse": "contact@exemple.fr", "personnes": [self.alex.pk], "effacer": "on", "signature_format": "auto"})
        b.refresh_from_db()
        self.assertEqual(b.mot_de_passe_chiffre, "")
        self.assertContains(self.client.get(reverse("boites_envoi")), "Compte du serveur")

    def test_changement_de_cle_reecrit_les_mots_de_passe(self):
        b = boite("contact@exemple.fr")
        avant = b.mot_de_passe_chiffre
        call_command("rechiffrer_secrets", stdout=StringIO())
        b.refresh_from_db()
        self.assertNotEqual(b.mot_de_passe_chiffre, avant)
        self.assertEqual(b.mot_de_passe, "secret-boite")

    @override_settings(EMAIL_BACKEND=SMTP)
    def test_compte_refuse_puis_trop_d_essais(self):
        refus = smtplib.SMTPAuthenticationError(535, b"non")
        donnees = {"adresse": "camille@exemple.fr", "mot_de_passe": "faux", "signature_format": "auto"}
        with mock.patch(SMTP + ".open", side_effect=refus) as ouvrir:
            for _ in range(boites.ESSAIS_MAX):
                self.assertContains(self.client.post(reverse("boite_perso_nouvelle"), donnees), "refuse ce compte")
            self.assertContains(self.client.post(reverse("boite_perso_nouvelle"), donnees), "Trop de mots de passe")
        self.assertEqual(ouvrir.call_count, boites.ESSAIS_MAX)
        self.assertFalse(BoiteEnvoi.objects.exists())


class Comptes(Base):
    def _envoyer(self, b):
        with override_settings(EMAIL_BACKEND=SMTP, ENVOIS_IMAP_ENVOYES="Sent", EMAIL_HOST_USER="serveur@exemple.fr",
                               EMAIL_HOST_PASSWORD="secret-serveur", ENVOIS_SMTP_MOT_DE_PASSE=""), \
                mock.patch(SMTP + ".send_messages", return_value=1) as envoi, \
                mock.patch("envois.services.imaplib.IMAP4_SSL") as imap:
            imap.return_value.__enter__.return_value.append.return_value = ("OK", [b""])
            services.envoyer(genre="relance", client=self.pro, a="x@duval.fr", objet="o", corps="c", pieces=[],
                             user=self.camille, boite=b)
        message = envoi.call_args[0][0][0]
        return message, imap.return_value.__enter__.return_value.login.call_args[0]

    def test_compte_dedie_pour_l_envoi_et_la_copie(self):
        boite("contact@exemple.fr", personnes=[self.camille], nom="Service commercial")
        message, imap = self._envoyer(boites.disponibles(self.camille)[0])
        self.assertEqual((message.connection.username, message.connection.password), ("contact@exemple.fr", "secret-boite"))
        self.assertEqual(imap, ("contact@exemple.fr", "secret-boite"))
        self.assertEqual(message.from_email, "Service commercial <contact@exemple.fr>")
        self.assertEqual(message.reply_to, ["contact@exemple.fr"])

    def test_alias_du_compte_du_serveur(self):
        boite("contact@exemple.fr", personnes=[self.camille], mot_de_passe="")
        message, imap = self._envoyer(boites.disponibles(self.camille)[0])
        self.assertEqual(message.connection.username, "serveur@exemple.fr")
        self.assertEqual(imap, ("serveur@exemple.fr", "secret-serveur"))
        self.assertEqual(message.from_email, "Camille Martin · Exemple <contact@exemple.fr>")

    def test_mot_de_passe_illisible_n_utilise_pas_le_compte_du_serveur(self):
        b = boite("camille@exemple.fr", self.camille)
        BoiteEnvoi.objects.filter(pk=b.pk).update(mot_de_passe_chiffre="v2:AAAA")
        with self.assertRaisesMessage(Exception, "saisir de nouveau"):
            services.envoyer(genre="relance", client=self.pro, a="x@duval.fr", objet="o", corps="c", pieces=[],
                             user=self.camille, boite=boites.disponibles(self.camille)[0])
        self.assertEqual(mail.outbox, [])


class Relances(Base):
    def setUp(self):
        super().setUp()
        self.julie = Contact.objects.create(prenom="Julie", nom="Duval", email="julie@duval.fr")
        self.affaire = Opportunite.objects.create(client=self.pro, contact=self.julie, intitule="Réseau de l'atelier",
                                                  etape=Etape.objects.filter(nature="en_cours").first())
        self.relance = Activite.objects.create(type="mail", objet="Relancer Julie", opportunite=self.affaire)
        self.url = reverse("relance_ecrire", args=[self.relance.pk])

    def test_bouton_sur_les_mails_a_faire_seulement(self):
        appel = Activite.objects.create(type="appel", objet="Appeler", client=self.pro)
        page = self.client.get(reverse("relances"))
        self.assertContains(page, self.url)
        self.assertNotContains(page, reverse("relance_ecrire", args=[appel.pk]))
        self.assertRedirects(self.client.get(reverse("relance_ecrire", args=[appel.pk])), reverse("relances"))
        self.assertContains(self.client.get(reverse("action_modifier", args=[self.relance.pk])), self.url)

    def test_prerempli_avec_le_devis_en_attente(self):
        prop = Proposition.objects.create(opportunite=self.affaire, objet="Câblage")
        prop.marquer(Proposition.Statut.ENVOYEE)
        page = self.client.get(self.url)
        self.assertContains(page, "julie@duval.fr")
        self.assertContains(page, "Bonjour Julie,")
        self.assertContains(page, f"notre devis {prop.numero} du")

    def test_prerempli_avec_le_brouillon_prepare(self):
        self.relance.resultat = ("À valider avant envoi.\r\nÀ : julie.perso@duval.fr\r\nObjet : Re: Merci de votre confiance\r\n\r\nBonjour Madame Duval,\r\n\r\n"
                                 "Merci pour votre accueil.\r\n\r\nBien cordialement,\r\nCamille")
        self.relance.save()
        initial = self.client.get(self.url).context["form"].initial
        self.assertEqual(initial["a"], "julie.perso@duval.fr")
        self.assertEqual(initial["objet"], "Re: Merci de votre confiance")
        self.assertEqual(initial["message"], "Bonjour Madame Duval,\n\nMerci pour votre accueil.\n\n"
                                             "Bien cordialement,\nCamille")
        self.client.post(self.url, {"de": "serveur", "a": "julie@duval.fr", "objet": initial["objet"],
                                    "message": initial["message"]})
        self.relance.refresh_from_db()
        self.assertTrue(self.relance.resultat.startswith("À valider avant envoi.\nMail « Re: Merci de votre confiance »"))
        self.assertNotIn("Merci pour votre accueil", self.relance.resultat)
        self.assertIn("Merci pour votre accueil", Envoi.objects.get().corps)

    def test_brouillon_sans_ligne_objet(self):
        self.relance.resultat = "Bonjour Julie,\n\nMerci pour hier."
        self.assertEqual(services.message_relance(self.relance), ("Réseau de l'atelier", self.relance.resultat))

    def test_note_interne_jamais_reprise_dans_le_mail(self):
        self.relance.resultat = "Pas joignable le lundi, attention au budget."
        self.assertNotIn("budget", services.message_relance(self.relance)[1])

    def test_envoi_depuis_la_boite_choisie(self):
        boite("camille@exemple.fr", self.camille)
        contact = boite("contact@exemple.fr", personnes=[self.camille])
        r = self.client.post(self.url, {"de": str(contact.pk), "a": "julie@duval.fr", "objet": "Votre projet",
                                        "message": "Bonjour Julie", "suivant": f"/affaires/{self.affaire.pk}/"})
        self.assertRedirects(r, reverse("affaire", args=[self.affaire.pk]))
        self.assertEqual(mail.outbox[0].from_email, "Camille Martin · Exemple <contact@exemple.fr>")
        self.relance.refresh_from_db()
        self.assertTrue(self.relance.fait)
        self.assertIn("envoyé à julie@duval.fr depuis contact@exemple.fr", self.relance.resultat)
        trace = Envoi.objects.get()
        self.assertEqual((trace.genre, trace.activite, trace.client, trace.par),
                         ("relance", self.relance, self.pro, self.camille))
        self.assertContains(self.client.get(reverse("client", args=[self.pro.pk])), "depuis contact@exemple.fr")
        self.assertContains(self.client.get(reverse("action_modifier", args=[self.relance.pk])), "Bonjour Julie")
        # Déjà partie : un second envoi du même formulaire ne renvoie rien.
        self.client.post(self.url, {"de": "serveur", "a": "julie@duval.fr", "objet": "x", "message": "y"})
        self.assertEqual(len(mail.outbox), 1)
        # La dernière boîte utilisée est proposée la fois suivante.
        self.assertEqual(boites.par_defaut(self.camille, boites.disponibles(self.camille)).adresse, "contact@exemple.fr")

    def test_boite_non_autorisee_refusee(self):
        interdite = boite("direction@exemple.fr", personnes=[self.alex])
        r = self.client.post(self.url, {"de": str(interdite.pk), "a": "julie@duval.fr", "objet": "x", "message": "y"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(mail.outbox, [])
        self.assertNotContains(r, "direction@exemple.fr")

    def test_sans_boite_l_envoi_est_bloque(self):
        boite("serveur@exemple.fr", personnes=[self.alex], mot_de_passe="")
        self.assertContains(self.client.get(self.url), "envoi ne vous est ouverte")
        self.client.post(self.url, {"de": "serveur", "a": "julie@duval.fr", "objet": "x", "message": "y"})
        self.assertEqual(mail.outbox, [])

    def test_echec_garde_la_relance_a_faire(self):
        with mock.patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("non")):
            r = self.client.post(self.url, {"de": "serveur", "a": "julie@duval.fr", "objet": "x", "message": "y"})
        self.assertContains(r, "pas parti")
        self.relance.refresh_from_db()
        self.assertFalse(self.relance.fait)
        self.assertEqual(Envoi.objects.get().statut, Envoi.Statut.ECHEC)

    def test_piste_sans_fiche_client(self):
        piste = Piste.objects.create(nom="Demande", contact_nom="Paul Roux", email="paul@roux.fr")
        a = Activite.objects.create(type="mail", objet="Répondre", piste=piste)
        url = reverse("relance_ecrire", args=[a.pk])
        self.assertContains(self.client.get(url), "Bonjour Paul Roux,")
        self.client.post(url, {"de": "serveur", "a": "paul@roux.fr", "objet": "x", "message": "y"})
        self.assertIsNone(Envoi.objects.get().client)
        self.assertEqual(len(mail.outbox), 1)
