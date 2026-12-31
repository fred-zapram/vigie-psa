"""Tâches de ticket, catégories réglables dans les Réglages, insertion d'un article dans la réponse."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from support import services
from support.models import Article, Categorie, Message, TacheTicket, Ticket

from .outils import donnees


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class TachesTicketTests(TestCase):
    def setUp(self):
        self.camille, self.pro, self.part, self.sophie, self.paul = donnees()
        self.lucas = User.objects.create_user("lucas", email="lucas@exemple.fr", password="x", is_staff=True,
                                              first_name="Lucas")
        from droits.models import GroupeAuthentik
        GroupeAuthentik.objects.get(nom="IT").membres.add(self.lucas)
        self.client.force_login(self.camille)
        self.t = services.creer_ticket(sujet="VPN du poste de Sophie", client=self.pro, demandeur=self.sophie,
                                       notifier=False)
        mail.outbox.clear()

    def test_panneau_et_bouton_sur_la_fiche(self):
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertContains(r, 'id="taches"')
        self.assertContains(r, "data-aller-tache")
        self.assertContains(r, 'id="id_tache_titre"')
        # Pour moi par défaut
        self.assertEqual(r.context["tache_form"]["assigne"].value(), self.camille.pk)

    def test_creer_une_tache_pour_soi(self):
        demain = timezone.localdate() + timedelta(days=1)
        r = self.client.post(f"/support/{self.t.numero}/taches/", {
            "titre": "Retirer la licence VPN", "assigne": self.camille.pk, "echeance": demain.isoformat()})
        self.assertRedirects(r, f"/support/{self.t.numero}/#taches", fetch_redirect_response=False)
        k = self.t.taches.get()
        self.assertEqual((k.titre, k.assigne, k.echeance, k.cree_par), ("Retirer la licence VPN", self.camille,
                                                                          demain, self.camille))
        self.assertFalse(k.faite)
        self.assertTrue(self.t.messages.filter(type=Message.Type.SYSTEME, texte__contains="Tâche ajoutée").exists())
        self.assertEqual(len(mail.outbox), 0)  # pas de mail à soi-même

    def test_tache_pour_un_collegue_le_previent(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/support/{self.t.numero}/taches/", {"titre": "Déployer l'application",
                                                                   "assigne": self.lucas.pk})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["lucas@exemple.fr"])
        self.assertIn("Déployer l'application", mail.outbox[0].subject)

    def test_titre_obligatoire(self):
        self.client.post(f"/support/{self.t.numero}/taches/", {"titre": "", "assigne": self.camille.pk})
        self.assertFalse(TacheTicket.objects.exists())

    def test_cocher_decocher_modifier_supprimer(self):
        k = TacheTicket.objects.create(ticket=self.t, titre="Vérifier la mise à jour", assigne=self.camille)
        self.client.post(f"/support/taches/{k.pk}/cocher/")
        k.refresh_from_db()
        self.assertTrue(k.faite)
        self.assertEqual(k.faite_par, self.camille)
        self.client.post(f"/support/taches/{k.pk}/cocher/")
        k.refresh_from_db()
        self.assertFalse(k.faite)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/support/taches/{k.pk}/modifier/", {"titre": "Vérifier la mise à jour 24H2",
                                                                  "assigne": self.lucas.pk, "echeance": ""})
        k.refresh_from_db()
        self.assertEqual((k.titre, k.assigne), ("Vérifier la mise à jour 24H2", self.lucas))
        self.assertEqual(len(mail.outbox), 1)
        self.client.post(f"/support/taches/{k.pk}/supprimer/")
        self.assertFalse(TacheTicket.objects.exists())

    def test_jamais_visible_du_client(self):
        TacheTicket.objects.create(ticket=self.t, titre="Retirer la licence VPN", assigne=self.camille)
        fil_client = self.t.messages.filter(type__in=(Message.Type.REPONSE, Message.Type.CLIENT))
        self.assertFalse(fil_client.filter(texte__contains="licence").exists())

    def test_ecran_mes_taches_et_pastille(self):
        hier = timezone.localdate() - timedelta(days=1)
        TacheTicket.objects.create(ticket=self.t, titre="Retirer la licence VPN", assigne=self.camille, echeance=hier)
        TacheTicket.objects.create(ticket=self.t, titre="Tâche de Lucas", assigne=self.lucas)
        r = self.client.get("/support/taches/")
        self.assertContains(r, "Retirer la licence VPN")
        self.assertNotContains(r, "Tâche de Lucas")
        self.assertContains(r, "En retard")
        self.assertEqual(r.context["nav_taches_ticket"], 1)
        self.assertTrue(r.context["nav_taches_ticket_retard"])
        r = self.client.get("/support/taches/?vue=toutes")
        self.assertContains(r, "Tâche de Lucas")
        r = self.client.get(f"/support/taches/?vue=toutes&agent={self.lucas.pk}")
        self.assertNotContains(r, "Retirer la licence VPN")

    def test_distinctes_des_taches_de_projet(self):
        TacheTicket.objects.create(ticket=self.t, titre="Retirer la licence VPN", assigne=self.camille)
        from projets.models import Tache
        self.assertFalse(Tache.objects.exists())


class CategoriesReglagesTests(TestCase):
    def setUp(self):
        self.camille, self.pro, *_ = donnees()
        self.admin = User.objects.create_superuser("alex", email="alex@exemple.fr", password="x")
        self.client.force_login(self.admin)
        self.messagerie = Categorie.objects.create(nom="Messagerie")
        self.outlook = Categorie.objects.create(nom="Outlook", parent=self.messagerie)

    def test_reserve_aux_administrateurs(self):
        self.client.force_login(self.camille)
        r = self.client.get("/reglages/tickets/categories/")
        self.assertNotEqual(r.status_code, 200)

    def test_liste_et_lien_dans_le_menu(self):
        r = self.client.get("/reglages/tickets/categories/")
        self.assertContains(r, "Outlook")
        self.assertContains(self.client.get("/reglages/"), 'href="/reglages/tickets/categories/"')

    def test_ajouter_et_sous_categorie(self):
        self.client.post("/reglages/tickets/categories/", {"nom": "Téléphonie IP", "ordre": 0,
                                                           "visible_portail": "on", "actif": "on"})
        telephonie = Categorie.objects.get(nom="Téléphonie IP")
        self.client.post("/reglages/tickets/categories/", {"nom": "Standard 3CX", "parent": telephonie.pk, "ordre": 0,
                                                           "actif": "on"})
        standard = Categorie.objects.get(nom="Standard 3CX")
        self.assertEqual(standard.parent, telephonie)
        self.assertFalse(standard.visible_portail)

    def test_pas_de_troisieme_niveau_ni_doublon(self):
        r = self.client.post("/reglages/tickets/categories/", {"nom": "outlook", "parent": self.messagerie.pk,
                                                               "ordre": 0, "actif": "on"})
        self.assertEqual(Categorie.objects.filter(nom__iexact="outlook").count(), 1)
        self.assertContains(r, "existe déjà")
        # Outlook n'est pas proposée comme parent (seulement les premiers niveaux)
        self.assertNotIn(self.outlook, r.context["form"].fields["parent"].queryset)
        # Une catégorie qui a des sous-catégories ne descend pas d'un niveau
        autre = Categorie.objects.create(nom="Téléphonie IP")
        r = self.client.post(f"/reglages/tickets/categories/{self.messagerie.pk}/", {
            "nom": "Messagerie", "parent": autre.pk, "ordre": 0, "actif": "on"})
        self.messagerie.refresh_from_db()
        self.assertIsNone(self.messagerie.parent)

    def test_renommer(self):
        self.client.post(f"/reglages/tickets/categories/{self.outlook.pk}/", {
            "nom": "Outlook et Exchange", "parent": self.messagerie.pk, "ordre": 2, "actif": "on"})
        self.outlook.refresh_from_db()
        self.assertEqual((self.outlook.nom, self.outlook.ordre), ("Outlook et Exchange", 2))

    def test_desactiver_garde_les_tickets_mais_ne_propose_plus(self):
        t = services.creer_ticket(sujet="Outlook plante", client=self.pro, notifier=False)
        t.categorie = self.outlook
        t.save()
        self.client.post(f"/reglages/tickets/categories/{self.outlook.pk}/activer/")
        self.outlook.refresh_from_db()
        self.assertFalse(self.outlook.actif)
        t.refresh_from_db()
        self.assertEqual(t.categorie, self.outlook)
        self.assertNotIn(self.outlook, Categorie.proposees())
        self.assertIn(self.outlook, Categorie.proposees(self.outlook))  # le ticket qui l'a la voit encore
        from support.forms import IncidentForm, ProprietesForm
        self.assertIn(self.outlook, ProprietesForm(instance=t).fields["categorie"].queryset)
        self.assertNotIn(self.outlook, IncidentForm().fields["categorie"].queryset)
        # Désactiver le premier niveau masque aussi ses sous-catégories
        self.client.post(f"/reglages/tickets/categories/{self.outlook.pk}/activer/")
        self.client.post(f"/reglages/tickets/categories/{self.messagerie.pk}/activer/")
        self.assertFalse(Categorie.proposees().filter(pk=self.outlook.pk).exists())

    def test_supprimer_seulement_si_inutilisee(self):
        t = services.creer_ticket(sujet="Outlook plante", client=self.pro, notifier=False)
        t.categorie = self.outlook
        t.save()
        self.client.post(f"/reglages/tickets/categories/{self.messagerie.pk}/supprimer/")
        self.assertTrue(Categorie.objects.filter(pk=self.messagerie.pk).exists())
        t.categorie = None
        t.save()
        self.client.post(f"/reglages/tickets/categories/{self.messagerie.pk}/supprimer/")
        self.assertFalse(Categorie.objects.filter(pk__in=[self.messagerie.pk, self.outlook.pk]).exists())


class InsererArticleTests(TestCase):
    def setUp(self):
        self.camille, self.pro, *_ = donnees()
        self.client.force_login(self.camille)
        self.t = services.creer_ticket(sujet="Le VPN ne se connecte plus", client=self.pro, notifier=False)
        self.vpn = Article.objects.create(titre="Reconnecter le VPN", resume="En trois étapes",
                                          contenu="Ouvrez le client VPN.\n\nCliquez sur Connecter.", mots_cles="vpn",
                                          statut=Article.Statut.PUBLIE)
        self.interne = Article.objects.create(titre="Procédure VPN interne", contenu="Console Fortigate…",
                                              mots_cles="vpn", statut=Article.Statut.PUBLIE,
                                              visibilite=Article.Visibilite.INTERNE)
        self.brouillon = Article.objects.create(titre="VPN brouillon", contenu="…", mots_cles="vpn")

    def test_bouton_sur_la_fiche(self):
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertContains(r, "data-article-ouvrir")
        self.assertContains(r, f'data-url="/support/{self.t.numero}/articles/"')

    def test_pas_de_bouton_sans_article_publie(self):
        Article.objects.update(statut=Article.Statut.BROUILLON)
        r = self.client.get(f"/support/{self.t.numero}/")
        self.assertNotContains(r, "data-article-ouvrir aria-haspopup")

    def test_suggestions_d_apres_le_sujet(self):
        d = self.client.get(f"/support/{self.t.numero}/articles/").json()
        self.assertTrue(d["suggestion"])
        titres = [a["titre"] for a in d["articles"]]
        self.assertIn("Reconnecter le VPN", titres)
        self.assertNotIn("VPN brouillon", titres)

    def test_recherche_lien_et_texte(self):
        d = self.client.get(f"/support/{self.t.numero}/articles/?q=vpn").json()
        par_titre = {a["titre"]: a for a in d["articles"]}
        public, interne = par_titre["Reconnecter le VPN"], par_titre["Procédure VPN interne"]
        self.assertTrue(public["lien"].endswith(f"/aide/{self.vpn.slug}/"))
        self.assertIn("Cliquez sur Connecter.", public["texte"])
        self.assertFalse(public["interne"])
        self.assertIsNone(interne["lien"])  # le client ne peut pas le lire : pas de lien
        self.assertTrue(interne["interne"])

    def test_html_colle_en_texte(self):
        Article.objects.filter(pk=self.vpn.pk).update(format=Article.Format.HTML, contenu="<p>Ouvrez <b>le client</b> VPN.</p>")
        d = self.client.get(f"/support/{self.t.numero}/articles/?q=Reconnecter").json()
        self.assertNotIn("<b>", d["articles"][0]["texte"])
