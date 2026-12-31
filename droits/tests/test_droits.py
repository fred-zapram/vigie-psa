from unittest import mock

from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from clients.models import Client
from comptes.oidc import AuthentikBackend
from droits.administration import OPTIONS
from droits.models import GroupeAuthentik, Module, Synchronisation
from droits.modules import module_de, modules_de, option_active
from droits.synchro import synchroniser


def membre(user, *noms):
    for nom in noms:
        GroupeAuthentik.objects.get_or_create(nom=nom)[0].membres.add(user)


class ReglageDeDepartTests(TestCase):
    def test_modules_et_groupes_de_depart(self):
        attendu = {"relation_client": (True, []), "commercial": (False, ["Sales"]), "commandes": (False, ["IT", "Sales"]),
                   "support": (False, ["IT"]), "documentation": (False, ["IT"]), "projet": (False, ["IT"]), "produits": (False, ["Office"]),
                   "achats": (False, ["Office"])}
        for m in Module.objects.all():
            self.assertEqual((m.tous, sorted(g.nom for g in m.groupes.all())), attendu[m.code], m.code)

    def test_adresses(self):
        self.assertEqual(module_de("/pipeline/"), "commercial")
        self.assertEqual(module_de("/support/12/"), "support")
        self.assertEqual(module_de("/documentation/3/"), "documentation")
        self.assertEqual(module_de("/projets/"), "projet")
        self.assertEqual(module_de("/produits/"), "produits")
        self.assertIsNone(module_de("/"))
        self.assertIsNone(module_de("/recherche/"))


class AccesTests(TestCase):
    def setUp(self):
        self.jp = User.objects.create_user("ak-jp", password="x", is_staff=True)
        self.client.force_login(self.jp)
        self.c = Client.objects.create(nom="Menuiserie Duval", statut="client")

    def test_utilisateur_simple_relation_client_seulement(self):
        self.assertEqual(modules_de(self.jp), {"relation_client"})
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'data-libelle="Clients"')
        for absent in ('data-libelle="Pipeline"', 'data-libelle="Tickets"', 'data-libelle="Projets"',
                       'data-libelle="Catalogue"', "Droits d'accès", "Prévision par mois"):
            self.assertNotContains(r, absent)
        self.assertEqual(self.client.get("/clients/").status_code, 200)
        for url in ["/pipeline/", "/pistes/", "/relances/", "/propositions/", "/affaires/nouvelle/",
                    "/support/", "/support/aide/", "/documentation/", "/documentation/1/secrets/", "/projets/", "/produits/",
                    "/contrats/", "/contrats/nouveau/", "/deplacements/"]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 403, url)
        self.assertContains(self.client.get("/pipeline/"), "Module Commerce réservé", status_code=403)

    def test_post_bloque_aussi(self):
        r = self.client.post("/relances/ajouter/", {"objet": "x", "client": self.c.pk})
        self.assertEqual(r.status_code, 403)

    def test_fiche_client_sans_commercial_ni_support(self):
        r = self.client.get(f"/clients/{self.c.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "/affaires/nouvelle/")
        self.assertNotContains(r, "<h2>Relances")
        self.assertNotContains(r, "/support/nouveau/")
        self.assertNotContains(r, "/documentation/")

    def test_recherche_filtree(self):
        r = self.client.get("/recherche/", {"q": "Duval"})
        self.assertContains(r, "Menuiserie Duval")
        self.assertNotIn("affaires", r.context["res"])

    def test_groupes_ouvrent_les_modules(self):
        membre(self.jp, "Sales", "IT", "Office")
        for url in ["/pipeline/", "/support/", "/documentation/", "/projets/", "/produits/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        r = self.client.get("/")
        self.assertContains(r, 'data-libelle="Pipeline"')
        self.assertContains(r, 'data-libelle="Projets"')

    def test_relation_client_peut_etre_fermee(self):
        Module.objects.filter(code="relation_client").update(tous=False)
        self.assertEqual(self.client.get("/clients/").status_code, 403)
        self.assertContains(self.client.get("/"), "Aucun module ne vous est encore ouvert")

    def test_reglages_et_admin_reserves(self):
        self.assertEqual(self.client.get("/reglages/droits/").status_code, 403)
        self.assertEqual(self.client.get("/admin/").status_code, 403)

    def test_administrateur_voit_tout(self):
        camille = User.objects.create_user("camille", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(camille)
        for url in ["/pipeline/", "/support/", "/projets/", "/produits/", "/reglages/droits/", "/admin/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_anonyme_toujours_renvoye_a_la_connexion(self):
        self.client.logout()
        self.assertRedirects(self.client.get("/pipeline/"), "/connexion/?next=/pipeline/")


@override_settings(OIDC_ACTIVE=True)
class PageDroitsTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", password="x", is_staff=True, is_superuser=True)
        self.jp = User.objects.create_user("ak-jp", password="x", is_staff=True, first_name="Jean-Philippe")
        self.client.force_login(self.camille)

    def test_page(self):
        r = self.client.get("/reglages/droits/")
        self.assertContains(r, "Droits d'accès")
        self.assertContains(r, "Sales")
        self.assertContains(r, "pas encore trouvés")  # groupes de départ jamais vus dans Authentik
        self.assertContains(r, "Jean-Philippe")
        self.assertContains(r, 'data-libelle="Pipeline"')  # le menu de l'administrateur reste complet

    def test_seuls_les_groupes_utilises_s_affichent(self):
        techniques = ["PSA - utilisateurs", "PSA - administrateurs", "Support - clients", "authentik Admins",
                      "1Password - utilisateurs", "Apple Business Manager - utilisateurs", "Nextcloud - utilisateurs"]
        for nom in techniques:
            GroupeAuthentik.objects.create(nom=nom, present=True)
        compta = GroupeAuthentik.objects.create(nom="Comptabilité", present=True)
        r = self.client.get("/reglages/droits/")
        for nom in techniques[1:]:
            self.assertNotContains(r, nom)
        self.assertNotContains(r, 'value="%d"> Comptabilité' % compta.pk)  # pas une case…
        self.assertContains(r, '<option value="%d">Comptabilité</option>' % compta.pk)  # …mais proposé
        self.assertContains(r, "groupes Authentik ignorés")
        self.client.post("/reglages/droits/", {"tous_relation_client": "1", "ajout_produits": compta.pk,
                                               "groupes_produits": [GroupeAuthentik.objects.get(nom="Office").pk]})
        self.assertEqual({g.nom for g in Module.objects.get(code="produits").groupes.all()}, {"Office", "Comptabilité"})
        r = self.client.get("/reglages/droits/")
        self.assertContains(r, 'value="%d"> Comptabilité' % compta.pk)

    def test_enregistrer(self):
        sales = GroupeAuthentik.objects.get(nom="Sales")
        techs = GroupeAuthentik.objects.get(nom="IT")
        r = self.client.post("/reglages/droits/", {
            "tous_relation_client": "1", "tous_commercial": "1",
            "groupes_support": [techs.pk, sales.pk], "groupes_projet": ["999999"]})
        self.assertRedirects(r, "/reglages/droits/")
        m = {x.code: x for x in Module.objects.all()}
        self.assertTrue(m["commercial"].tous)
        self.assertEqual(set(m["support"].groupes.all()), {techs, sales})
        self.assertFalse(m["projet"].groupes.exists())  # identifiant inconnu ignoré
        self.assertFalse(m["produits"].groupes.exists())
        self.assertIn("commercial", modules_de(self.jp))


REPONSE = {"pagination": {"next": 0}, "results": [
    {"pk": "u-sales", "name": "Sales", "users_obj": [{"uid": "jp", "email": "jp@exemple.fr"}]},
    {"pk": "u-crm", "name": "PSA - utilisateurs", "users_obj": [{"uid": "jp"}, {"uid": "autre", "email": "x@y.fr"}]},
    {"pk": "u-new", "name": "Comptabilité", "users_obj": []},
]}


@override_settings(SUPPORT_AUTHENTIK_JETON="jeton")
class SynchronisationTests(TestCase):
    def setUp(self):
        self.jp = User.objects.create_user("ak-jp", is_staff=True)
        self.ancien = User.objects.create_user("ak-zz", is_staff=True, email="Ancien@exemple.fr")
        membre(self.jp, "Techs")  # groupe disparu d'Authentik

    def test_synchroniser(self):
        with mock.patch("droits.synchro.authentik._appel", return_value=REPONSE) as appel:
            resume = synchroniser()
        self.assertEqual(appel.call_args_list[0].kwargs["include_users"], "true")
        self.assertIn("3 groupes lus", resume)
        self.assertEqual({g.nom for g in self.jp.groupes_authentik.all()}, {"Sales", "PSA - utilisateurs"})
        self.assertFalse(self.ancien.groupes_authentik.exists())
        self.assertEqual(GroupeAuthentik.objects.get(nom="Sales").uuid, "u-sales")
        self.assertTrue(GroupeAuthentik.objects.get(nom="Comptabilité").present)
        self.assertIs(GroupeAuthentik.objects.get(nom="Techs").present, False)
        self.assertIn("commercial", modules_de(self.jp))
        self.assertNotIn("support", modules_de(self.jp))
        self.assertTrue(Synchronisation.objects.get().reussie)

    def test_rattachement_par_adresse_mail(self):
        reponse = {"pagination": {"next": 0}, "results": [
            {"pk": "u-it", "name": "IT", "users_obj": [{"uid": "autre-forme", "email": "ancien@exemple.fr"}]}]}
        with mock.patch("droits.synchro.authentik._appel", return_value=reponse):
            synchroniser()
        self.assertEqual([g.nom for g in self.ancien.groupes_authentik.all()], ["IT"])

    def test_pages_suivantes(self):
        pages = [{"pagination": {"next": 2}, "results": [{"pk": "a", "name": "A"}]},
                 {"pagination": {"next": 0}, "results": [{"pk": "b", "name": "B"}]}]
        with mock.patch("droits.synchro.authentik._appel", side_effect=pages):
            synchroniser()
        self.assertTrue(GroupeAuthentik.objects.filter(nom__in=["A", "B"], present=True).count() == 2)

    def test_bouton(self):
        camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)
        self.client.force_login(camille)
        with mock.patch("droits.synchro.authentik._appel", return_value=REPONSE):
            r = self.client.post("/reglages/droits/synchroniser/", follow=True)
        self.assertContains(r, "3 groupes lus dans Authentik")

    @override_settings(SUPPORT_AUTHENTIK_JETON="")
    def test_sans_jeton(self):
        camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)
        self.client.force_login(camille)
        r = self.client.post("/reglages/droits/synchroniser/", follow=True)
        self.assertContains(r, "il manque le jeton Authentik")


@override_settings(OIDC_RP_CLIENT_ID="x", OIDC_RP_CLIENT_SECRET="y",
                   OIDC_OP_TOKEN_ENDPOINT="https://idp/t", OIDC_OP_USER_ENDPOINT="https://idp/u",
                   OIDC_OP_JWKS_ENDPOINT="https://idp/j")
class ConnexionTests(TestCase):
    def test_groupes_relus_a_chaque_connexion(self):
        b = AuthentikBackend()
        claims = {"sub": "jp", "email": "jp@exemple.fr", "name": "Julien Perrin",
                  "groups": ["PSA - utilisateurs", "Sales"]}
        u = b.create_user(claims)
        self.assertIn("commercial", modules_de(u))
        self.assertTrue(GroupeAuthentik.objects.get(nom="Sales").present)
        u = b.update_user(u, {**claims, "groups": ["PSA - utilisateurs"]})
        self.assertEqual(modules_de(u), {"relation_client"})


class OrdreMenuTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(self.camille)

    def test_ordre_par_defaut_puis_choisi(self):
        r = self.client.get("/")
        self.assertContains(r, 'data-module="relation_client" style="order:1"')
        r = self.client.post("/preferences/menu/", {"ordre": '["support", "inconnu", "commercial", "support"]'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["ordre"]["support"], 1)
        r = self.client.get("/")
        self.assertContains(r, 'data-module="support" style="order:1"')
        self.assertContains(r, 'data-module="commercial" style="order:2"')
        self.assertContains(r, 'data-module="relation_client" style="order:3"')

    def test_propre_a_chacun(self):
        self.client.post("/preferences/menu/", {"ordre": '["produits"]'})
        jp = User.objects.create_user("ak-jp", is_staff=True)
        self.client.force_login(jp)
        self.assertContains(self.client.get("/"), 'data-module="relation_client" style="order:1"')

    def test_refus(self):
        self.assertEqual(self.client.get("/preferences/menu/").status_code, 405)
        self.assertEqual(self.client.post("/preferences/menu/", {"ordre": "{x"}).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.post("/preferences/menu/", {"ordre": "[]"}).status_code, 403)


class MenuParModulesTests(TestCase):
    """Commerce : Devis, Bons de commande, Facturation, Contrats ; Déplacements dans Produits et services ;
    Documentation clients dans Relation client, sans changer qui peut l'ouvrir."""

    def test_ordre_des_liens_pour_un_administrateur(self):
        camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)
        self.client.force_login(camille)
        html = self.client.get("/").content.decode()
        commerce = html[html.index('data-module="commercial"'):html.index('data-module="relation_client"')]
        rangs = [commerce.index(f'data-libelle="{x}"') for x in ("Devis", "Bons de commande", "Facturation", "Contrats")]
        self.assertEqual(rangs, sorted(rangs))
        self.assertIn(">Commerce<", commerce)
        self.assertNotIn('data-module="commandes"', html)
        self.assertNotIn('data-module="documentation"', html)
        relation = html[html.index('data-module="relation_client"'):]
        relation = relation[:relation.index('data-module="', 30)]
        self.assertIn('data-libelle="Documentation clients"', relation)
        self.assertNotIn('data-libelle="Contrats"', relation)
        produits = html[html.index('data-module="produits"'):]
        self.assertIn('data-libelle="Déplacements"', produits[:produits.index('data-libelle="Réglages')])

    def test_bons_de_commande_sans_commerce(self):
        it = User.objects.create_user("ak-it", is_staff=True)
        membre(it, "IT")
        self.client.force_login(it)
        r = self.client.get("/")
        self.assertContains(r, 'data-libelle="Bons de commande"')
        self.assertContains(r, 'data-libelle="Documentation clients"')
        self.assertNotContains(r, 'data-libelle="Devis"')
        self.assertNotContains(r, 'data-libelle="Contrats"')
        self.assertEqual(self.client.get("/commandes/").status_code, 200)
        self.assertEqual(self.client.get("/contrats/").status_code, 403)

    def test_documentation_reste_reservee(self):
        jp = User.objects.create_user("ak-jp", is_staff=True)
        self.client.force_login(jp)
        r = self.client.get("/")
        self.assertContains(r, 'data-libelle="Clients"')
        self.assertNotContains(r, 'data-libelle="Documentation clients"')
        self.assertEqual(self.client.get("/documentation/").status_code, 403)
        self.assertEqual(module_de("/deplacements/"), "produits")
        self.assertEqual(module_de("/contrats/"), "commercial")


class ReplisMenuTests(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)
        self.client.force_login(self.camille)

    def test_replier_puis_deplier(self):
        self.assertContains(self.client.get("/"), 'aria-expanded="true"')
        r = self.client.post("/preferences/menu/replis/", {"replis": '["support", "reglages", "inconnu", "support"]'})
        self.assertEqual(r.json()["replis"], ["support"])  # « Réglages » n'est plus un groupe
        r = self.client.get("/")
        self.assertContains(r, 'class="nav-groupe nav-groupe--replie" data-module="support"')
        self.assertContains(r, 'class="nav-groupe" data-module="commercial"')
        self.client.post("/preferences/menu/replis/", {"replis": "[]"})
        self.assertNotContains(self.client.get("/"), "nav-groupe--replie")

    def test_ordre_garde(self):
        self.client.post("/preferences/menu/", {"ordre": '["support"]'})
        self.client.post("/preferences/menu/replis/", {"replis": '["support"]'})
        self.assertContains(self.client.get("/"), 'data-module="support" style="order:1"')

    def test_propre_a_chacun_et_refus(self):
        self.client.post("/preferences/menu/replis/", {"replis": '["relation_client"]'})
        self.client.force_login(User.objects.create_user("ak-jp", is_staff=True))
        self.assertNotContains(self.client.get("/"), "nav-groupe--replie")
        self.assertEqual(self.client.post("/preferences/menu/replis/", {"replis": "{x"}).status_code, 400)
        self.assertEqual(self.client.get("/preferences/menu/replis/").status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post("/preferences/menu/replis/", {"replis": "[]"}).status_code, 403)


class PageReglagesTests(TestCase):
    """Une seule entrée « Réglages » dans la barre latérale ; les écrans sont sur la page, par chapitre."""
    ECRANS = ("/reglages/utilisateurs/", "/reglages/droits/", "/reglages/tickets/categories/", "/reglages/boites-envoi/",
              "/reglages/integrations/", "/reglages/importation/", "/reglages/installation/", "/reglages/mises-a-jour/", "/admin/")

    def setUp(self):
        self.camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)

    def test_page_par_chapitres(self):
        self.client.force_login(self.camille)
        r = self.client.get("/reglages/")
        for titre in ("Équipe et accès", "Tickets et e-mails", "Connexions et données", "Logiciel"):
            self.assertContains(r, f"{titre}</h2>")
        for url in self.ECRANS:
            self.assertContains(r, f'href="{url}"', count=1)
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(r, "1 compte<")

    def test_une_seule_entree_dans_le_menu(self):
        self.client.force_login(self.camille)
        r = self.client.get("/")
        self.assertContains(r, 'data-libelle="Réglages"', count=1)
        for url in self.ECRANS:
            self.assertNotContains(r, f'href="{url}"')

    def test_entree_active_et_retour_depuis_un_ecran(self):
        self.client.force_login(self.camille)
        r = self.client.get("/reglages/droits/")
        self.assertContains(r, 'data-libelle="Réglages" aria-current="page"')
        self.assertContains(r, '<div class="surtitre"><a href="/reglages/">Réglages</a></div>', html=True)

    def test_reservee_aux_administrateurs(self):
        self.client.force_login(User.objects.create_user("ak-jp", is_staff=True))
        self.assertNotContains(self.client.get("/"), 'data-libelle="Réglages"')
        self.assertEqual(self.client.get("/reglages/").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/reglages/").status_code, 302)


class AdministrationTests(TestCase):
    """/admin/ dans l'habillage du logiciel : accueil en chapitres, listes et fiches de Django habillées."""

    def setUp(self):
        self.camille = User.objects.create_user("camille", is_staff=True, is_superuser=True)
        self.client.force_login(self.camille)

    def test_accueil_mene_a_toutes_les_donnees(self):
        r = self.client.get("/admin/")
        for titre in ("Support", "Ventes et stock", "Journaux", "Toutes les données"):
            self.assertContains(r, f"{titre}</h2>")
        for modele in admin.site._registry:
            url = reverse(f"admin:{modele._meta.app_label}_{modele._meta.model_name}_changelist")
            self.assertContains(r, f'href="{url}"', count=1 if option_visible(modele) else 0)

    def test_toutes_les_listes_et_les_fiches_d_ajout_s_ouvrent(self):
        for modele, reglage in admin.site._registry.items():
            base = f"admin:{modele._meta.app_label}_{modele._meta.model_name}"
            r = self.client.get(reverse(f"{base}_changelist"))
            if not option_visible(modele):
                continue
            self.assertContains(r, 'data-libelle="Réglages" aria-current="page"')
            self.assertContains(r, 'aria-current="page"', count=1)
            if reglage.has_add_permission(r.wsgi_request):
                self.assertContains(self.client.get(reverse(f"{base}_add")), 'class="administration')

    def test_fenetre_de_choix_sans_barre_laterale(self):
        r = self.client.get("/admin/clients/client/add/?_popup=1")
        self.assertNotContains(r, 'data-libelle="Réglages"')
        self.assertContains(r, 'name="_popup"')

    def test_reservee_aux_administrateurs(self):
        self.client.force_login(User.objects.create_user("ak-jp", is_staff=True))
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/admin/").status_code, 302)


def option_visible(modele):
    option = OPTIONS.get(modele._meta.app_label)
    return not option or option_active(option)
