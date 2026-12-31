"""Modifier le plan d'un client, la corbeille, et les modèles."""
import importlib

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from clients.models import Client
from documentation import generation, structure
from documentation.modeles_depart import BLOCS, MODELES, lignes
from documentation.models import Documentation, ModeleDocumentation, Section
from droits.models import GroupeAuthentik
from langues import donnees_depart


class TitresTests(SimpleTestCase):
    def test_decouper_et_recoller(self):
        md = "Avant\n\n## Un\n\ntexte\n\n### Détail\n\n## Deux\n\n```\n## pas un titre\n```"
        self.assertEqual(structure.titres(md), ["Un", "Deux"])
        self.assertEqual(structure.recoller(structure.decouper(md)), md)
        self.assertEqual(structure.recoller(structure.decouper("")), "")


class Base(TestCase):
    def setUp(self):
        self.camille = User.objects.create_user("camille", password="x", is_staff=True)
        GroupeAuthentik.objects.get_or_create(nom="IT")[0].membres.add(self.camille)
        self.client.force_login(self.camille)
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        self.doc = Documentation.pour(self.ferme)
        self.url = f"/documentation/{self.ferme.pk}/plan/"

    def section(self, cle):
        return self.doc.sections.get(cle=cle)

    def geste(self, geste, url=None, **champs):
        r = self.client.post(url or self.url, {"geste": geste, **champs})
        self.assertEqual(r.status_code, 302)
        return r

    def plan(self):
        return [(s.partie, s.chapitre, s.titre) for s in Section.objects.filter(documentation=self.doc)]


class GestesTests(Base):
    def test_ajouter_a_chaque_niveau(self):
        self.geste("ajouter:partie")
        self.assertEqual(self.plan()[-1], ("Nouvelle partie", "Nouveau chapitre", ""))
        self.geste(f"ajouter:chapitre:{self.section('vision').pk}")
        self.assertIn(("Philosophie", "Nouveau chapitre", ""), self.plan())
        self.geste(f"ajouter:section:{self.section('vision').pk}")
        chapitre = [t for _p, c, t in self.plan() if c == "Règles et objectifs IT"]
        self.assertEqual(chapitre, ["Vision globale", "Règles de documentation", "Nouvelle section"])
        s = self.section("vision")
        r = self.geste(f"ajouter:titre:{s.pk}")
        self.assertTrue(r.url.endswith(f"#l-titre-{s.pk}-1"))
        self.assertEqual(self.section("vision").contenu, "## Nouveau titre\n\n[[à rédiger]]")

    def test_section_dans_un_chapitre_vide_ou_deja_redige(self):
        self.geste(f"ajouter:section:{self.section('normes').pk}")
        self.assertEqual([t for _p, c, t in self.plan() if c == "Régulations et normes"], ["Nouvelle section"])
        pssi = self.section("pssi")
        Section.objects.filter(pk=pssi.pk).update(contenu="Règle du client")
        self.geste(f"ajouter:section:{pssi.pk}")
        self.assertEqual([t for _p, c, t in self.plan() if c == "Politique de sécurité SI"], ["", "Nouvelle section"])
        self.assertEqual(self.section("pssi").contenu, "Règle du client")

    def test_renommer(self):
        s = self.section("vision")
        Section.objects.filter(pk=s.pk).update(contenu="## Avant\n\nTexte")
        self.geste(f"renommer:partie:{s.pk}", nom="Principes")
        self.geste(f"renommer:chapitre:{s.pk}", nom="  Nos   règles ")
        self.geste(f"renommer:section:{s.pk}", nom="Objectif")
        self.geste(f"renommer:titre:{s.pk}:1", nom="Après", **{f"ancien-{s.pk}-1": "Avant"})
        s = self.section("vision")
        self.assertEqual((s.partie, s.chapitre, s.titre, s.contenu),
                         ("Principes", "Nos règles", "Objectif", "## Après\n\nTexte"))
        self.assertEqual({p for p, *_ in self.plan()}, {"Principes", "Documentation d'état", "Procédures"})
        self.geste(f"renommer:section:{s.pk}", nom="  ")
        self.assertEqual(self.section("vision").titre, "Objectif")

    def test_deux_chapitres_voisins_de_meme_nom_restent_distincts(self):
        self.geste(f"renommer:chapitre:{self.section('pssi').pk}", nom="Régulations et normes")
        self.geste(f"renommer:chapitre:{self.section('nommage').pk}", nom="Régulations et normes")
        noms = [self.section(c).chapitre for c in ("normes", "nommage", "pssi")]
        self.assertEqual(noms, ["Régulations et normes", "Régulations et normes (2)", "Régulations et normes"])

    def test_deplacer(self):
        self.geste(f"descendre:partie:{self.section('vision').pk}")
        self.assertEqual(list(dict.fromkeys(p for p, *_ in self.plan())),
                         ["Documentation d'état", "Philosophie", "Procédures"])
        self.geste(f"monter:section:{self.section('regles').pk}")
        self.assertLess(self.section("regles").ordre, self.section("vision").ordre)
        # Au bord, la section passe dans le chapitre voisin et le chapitre par la partie voisine.
        self.geste(f"descendre:section:{self.section('vision').pk}")
        self.assertEqual(self.section("vision").chapitre, "Régulations et normes")
        self.geste(f"descendre:chapitre:{self.section('decisions').pk}")
        self.assertEqual(self.section("decisions").partie, "Procédures")
        self.assertEqual(self.doc.sections.filter(chapitre="").count(), 0)

    def test_glisser_deposer(self):
        self.geste(f"poser:section:{self.section('imprimantes').pk}:{self.section('m365').pk}")
        self.assertEqual(self.section("imprimantes").chapitre, "Services cloud")
        self.assertLess(self.section("imprimantes").ordre, self.section("m365").ordre)

    def test_un_chapitre_garde_sa_place_sans_section(self):
        s = self.section("comptes")
        self.geste(f"supprimer:section:{s.pk}")
        self.assertIn(("Procédures", "Mémos", ""), self.plan())

    def test_corbeille(self):
        s = self.section("serveurs")
        Section.objects.filter(pk=s.pk).update(contenu="NAS : {{secret:nas_admin}}")
        self.geste(f"supprimer:chapitre:{self.section('reseau').pk}")
        self.assertFalse(self.doc.sections.filter(chapitre="Site principal").exists())
        x = self.doc.corbeille.get()  # les sections vides n'y vont pas
        self.assertEqual((x.titre, x.contenu, x.supprimee_par), ("Serveurs", "NAS : {{secret:nas_admin}}", self.camille))
        self.assertNotIn("nas_admin", generation.tex(self.doc))
        self.assertContains(self.client.get(self.url), "Corbeille")
        self.geste(f"restaurer::{x.pk}")
        s = self.section("serveurs")
        self.assertEqual((s.partie, s.chapitre, s.contenu), ("Documentation d'état", "Site principal", x.contenu))
        self.assertFalse(self.doc.corbeille.exists())

    def test_une_section_remise_reprend_sa_place(self):
        Section.objects.filter(pk=self.section("vision").pk).update(contenu="Texte")
        avant = self.plan()
        self.geste(f"supprimer:section:{self.section('vision').pk}")
        self.assertNotEqual(self.plan(), avant)
        self.geste(f"restaurer::{self.doc.corbeille.get().pk}")
        self.assertEqual(self.plan(), avant)

    def test_supprimer_un_titre_garde_son_texte(self):
        s = self.section("serveurs")
        Section.objects.filter(pk=s.pk).update(contenu="## NAS\n\nAu sous-sol\n\n## Hôte\n\nBaie 2")
        # Le texte a changé depuis l'affichage : rien n'est supprimé.
        self.geste(f"supprimer:titre:{s.pk}:1", **{f"ancien-{s.pk}-1": "Autre"})
        self.assertIn("NAS", self.section("serveurs").contenu)
        self.geste(f"supprimer:titre:{s.pk}:1", **{f"ancien-{s.pk}-1": "NAS"})
        self.assertEqual(self.section("serveurs").contenu, "## Hôte\n\nBaie 2")
        self.assertEqual(self.doc.corbeille.get().contenu, "Au sous-sol")

    def test_section_d_un_autre_client_refusee(self):
        autre = Documentation.pour(Client.objects.create(nom="Autre", statut="client"))
        s = autre.sections.first()
        self.geste(f"supprimer:partie:{s.pk}")
        self.assertEqual(autre.sections.count(), 24)
        self.assertEqual(self.doc.sections.count(), 24)

    def test_gestes_inconnus_sans_effet(self):
        s = self.section("vision")
        for geste in ("", "exploser:partie:1", "monter", "poser:titre:1:2", f"ajouter:roman:{s.pk}", "bloc"):
            with self.subTest(geste=geste):
                self.geste(geste)
        self.assertEqual(self.doc.sections.count(), 24)

    def test_plan_vide(self):
        for _i in range(3):
            self.geste(f"supprimer:partie:{self.doc.sections.first().pk}")
        self.assertEqual(self.doc.sections.count(), 0)
        self.assertRedirects(self.client.get(f"/documentation/{self.ferme.pk}/"), self.url)
        self.assertContains(self.client.get(self.url), "Ce plan est vide")
        self.assertEqual(self.client.get(f"/documentation/{self.ferme.pk}/generer/").status_code, 200)
        self.geste("bloc", bloc="service", bloc_nom="Nextcloud")
        self.assertEqual(self.doc.sections.count(), 6)

    def test_blocs(self):
        self.geste("bloc", bloc="site", bloc_nom="Pusignan")
        self.geste("bloc", bloc="site", bloc_nom="Lyon")
        chapitres = list(dict.fromkeys(c for _p, c, _t in self.plan()))
        i = chapitres.index("Site principal")
        self.assertEqual(chapitres[i:i + 4], ["Site principal", "Site : Pusignan", "Site : Lyon", "Configurations standardisées"])
        self.assertIn("wifi_bureau", self.section("site2-reseau").trame)
        self.geste("bloc", bloc="service", bloc_nom="Mail", bloc_partie=self.section("vision").pk)
        self.assertEqual(self.section("service1-fiche").partie, "Philosophie")

    def test_reponse_sans_rechargement(self):
        r = self.client.post(self.url, {"geste": "ajouter:partie"}, headers={"X-Requested-With": "fetch"})
        self.assertContains(r, "data-nommer")
        self.assertContains(r, "Nouvelle partie")

    def test_pdf_suit_le_plan(self):
        self.geste(f"renommer:partie:{self.section('vision').pk}", nom="Nos principes")
        self.geste("bloc", bloc="application", bloc_nom="Devis & co")
        tex = generation.tex(self.doc)
        self.assertIn(r"\part{Nos principes}", tex)
        self.assertIn(r"\chapter{Application : Devis \& co}", tex)


class ModelesTests(Base):
    def test_modeles_de_depart(self):
        self.assertEqual([(m.nom, m.sections.count()) for m in ModeleDocumentation.objects.all()],
                         [(m["nom"], len(lignes(m))) for m in MODELES])
        for m in MODELES:
            cles = [x[0] for x in lignes(m)]
            self.assertEqual(len(cles), len(set(cles)), m["nom"])
            for cle, partie, chapitre, titre, aide in lignes(m):
                self.assertTrue(len(cle) <= 40 and len(partie) <= 60 and len(chapitre) <= 120 and len(aide) <= 200)

    def test_conseille_selon_le_type_de_client(self):
        attendus = {"tpe": "Essentielle", "association": "Essentielle", "pme": "Complète", "": "Complète",
                    "collectivite": "Cartographie et sécurité", "particulier": "Particulier"}
        for categorie, nom in attendus.items():
            c = Client.objects.create(nom=f"Client {categorie}", statut="client", categorie=categorie)
            self.assertEqual(ModeleDocumentation.conseille(c).nom, nom, categorie)

    def test_sans_aucun_modele(self):
        ModeleDocumentation.objects.all().delete()
        self.assertEqual(self.doc.sections.count(), 24)  # la documentation existante ne bouge pas
        autre = Client.objects.create(nom="Autre", statut="client")
        self.assertEqual(self.client.get(f"/documentation/{autre.pk}/").status_code, 200)
        self.client.post(f"/documentation/{autre.pk}/")
        self.assertEqual(autre.documentation.sections.count(), 24)

    def test_modifier_un_modele_ne_touche_pas_les_clients(self):
        m = self.doc.modele
        url = f"/documentation/modeles/{m.pk}/"
        self.geste(f"ajouter:chapitre:{m.sections.first().pk}", url=url)
        self.geste(f"supprimer:section:{m.sections.get(cle='mdm').pk}", url=url)
        self.assertEqual(m.sections.count(), 24)
        self.assertEqual(self.doc.sections.count(), 24)
        self.assertTrue(self.doc.sections.filter(cle="mdm").exists())
        # La nouvelle section du modèle se reprend d'un clic, et seulement celle qu'on coche.
        nouvelle = m.sections.get(cle="x-chapitre")
        self.assertEqual(structure.manquantes(self.doc), [nouvelle])
        self.client.post(self.url, {"action": "completer", "section": [nouvelle.pk]})
        self.assertEqual(self.section("x-chapitre").chapitre, "Nouveau chapitre")

    def test_changer_de_modele_garde_les_textes(self):
        self.doc.sections.filter(cle="sauvegardes").update(contenu="Chaque nuit")
        self.doc.sections.filter(cle="abm").update(contenu="Organisation 42")
        m = ModeleDocumentation.objects.get(nom="Essentielle")
        self.client.post(self.url, {"action": "modele", "modele": m.pk})
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.modele, m)
        self.assertEqual((self.section("sauvegardes").contenu, self.section("sauvegardes").partie),
                         ("Chaque nuit", "Ce qui est en place"))
        self.assertEqual((self.section("abm").contenu, self.section("abm").chapitre), ("Organisation 42", "Services cloud"))
        self.assertEqual(self.doc.sections.count(), 12)

    def test_en_faire_un_modele_sans_les_textes(self):
        self.doc.sections.filter(cle="serveurs").update(contenu="Donnée confidentielle")
        r = self.client.post(self.url, {"action": "enregistrer_modele", "nom": "Agricole"})
        m = ModeleDocumentation.objects.get(nom="Agricole")
        self.assertRedirects(r, f"/documentation/modeles/{m.pk}/")
        self.assertEqual(m.sections.count(), 24)
        self.assertFalse(m.sections.filter(contenu__contains="confidentielle").exists())
        self.assertIn("Compte admin", m.sections.get(cle="serveurs").contenu)
        self.client.post(self.url, {"action": "enregistrer_modele", "nom": "agricole"})
        self.assertEqual(ModeleDocumentation.objects.filter(nom__iexact="agricole").count(), 1)

    def test_creer_regler_supprimer(self):
        self.client.post("/documentation/modeles/", {"nom": "Vide", "source": ""})
        vide = ModeleDocumentation.objects.get(nom="Vide")
        self.assertContains(self.client.get(f"/documentation/modeles/{vide.pk}/"), "Ce plan est vide")
        self.client.post("/documentation/modeles/", {"nom": "Copie", "source": self.doc.modele.pk})
        m = ModeleDocumentation.objects.get(nom="Copie")
        self.assertEqual(m.sections.count(), 24)
        self.client.post(f"/documentation/modeles/{m.pk}/reglages/", {"nom": "Copie 2", "categories": ["tpe"]})
        m.refresh_from_db()
        self.assertEqual((m.nom, m.categories, m.actif), ("Copie 2", ["tpe"], False))
        s = m.sections.get(cle="vision")
        self.client.post(f"/documentation/modeles/{m.pk}/section/{s.pk}/", {"aide": "Pourquoi", "contenu": "## But"})
        s.refresh_from_db()
        self.assertEqual((s.aide, s.contenu), ("Pourquoi", "## But"))
        self.assertContains(self.client.get(f"/documentation/modeles/{m.pk}/section/{s.pk}/"), "<h3>But</h3>")
        self.client.post(f"/documentation/modeles/{m.pk}/reglages/", {"supprimer": "1"})
        self.assertFalse(ModeleDocumentation.objects.filter(pk=m.pk).exists())
        self.assertContains(self.client.get("/documentation/modeles/"), "Complète")

    def test_contenu_type_vide_reste_vide(self):
        """Une trame effacée du modèle ne revient pas par celle livrée avec le logiciel."""
        s = self.doc.sections.exclude(trame="").first()
        self.doc.sections.filter(pk=s.pk).update(trame="", contenu="")
        self.assertContains(self.client.get(f"/documentation/{self.doc.client.pk}/?section={s.pk}"), "data-trame")
        self.doc.modele.sections.filter(cle=s.cle).update(contenu="")
        self.assertNotContains(self.client.get(f"/documentation/{self.doc.client.pk}/?section={s.pk}"), "data-trame")

    def test_reserve_au_module(self):
        self.client.force_login(User.objects.create_user("autre", password="x", is_staff=True))
        for url in (self.url, "/documentation/modeles/"):
            self.assertNotEqual(self.client.get(url).status_code, 200)

    def test_documentations_existantes_rattachees_sans_changement(self):
        from django.apps import apps
        avant = self.plan()
        Documentation.objects.update(modele=None)
        importlib.import_module("documentation.migrations.0005_modeles_de_depart").creer(apps, None)
        self.doc.refresh_from_db()
        self.assertEqual(self.doc.modele.nom, "Complète")
        self.assertEqual((self.plan(), ModeleDocumentation.objects.count()), (avant, 6))

    def test_modeles_intacts_traduits(self):
        self.doc.modele.sections.filter(cle="vision").update(titre="Titre maison")
        donnees_depart.adapter("en-us")
        m = ModeleDocumentation.objects.get(pk=self.doc.modele_id)
        self.assertEqual((m.nom, m.sections.get(cle="vision").titre, m.sections.get(cle="serveurs").titre),
                         ("Complete", "Titre maison", "Servers"))
        donnees_depart.adapter("fr")
        self.assertEqual(ModeleDocumentation.objects.get(pk=m.pk).nom, "Complète")

    def test_blocs_bien_formes(self):
        for code, (_libelle, chapitre, sections) in BLOCS.items():
            self.assertIn("%(nom)s", chapitre)
            self.assertEqual(len({c for c, *_ in sections}), len(sections), code)
