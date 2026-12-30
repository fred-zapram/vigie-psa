from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from config.version import VERSION
from mises_a_jour import services
from mises_a_jour.models import Deploiement, Reglage


def suivante(n=1):
    maj, mineure, _corr = services.numero(VERSION)
    return f"{maj}.{mineure + n}.0"


def journal(*versions):
    texte = "# Journal des versions\n\n## [Non publié]\n\n- pas encore là\n\n"
    for v in versions:
        texte += f"## [{v}] - 2027-01-0{versions.index(v) + 1}\n\nVersion {v}.\n\n### Ajouté\n\n- Nouveauté **{v}**.\n\n"
    texte += f"## [{VERSION}] - 2026-12-18\n\n- Installée.\n\n[{VERSION}]: https://example.com/compare\n"
    return texte


class Reponse:
    def __init__(self, status=200, corps=b'{"message": "ok"}'):
        self.status, self.corps = status, corps

    def read(self, n=-1):
        return self.corps

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ServicesTests(TestCase):
    def test_numero_et_comparaison(self):
        self.assertEqual(services.numero("v2.10.1"), (2, 10, 1))
        self.assertEqual(services.numero("2.4"), (2, 4, 0))
        self.assertTrue(services.plus_recente("2.10.0", "2.9.9"))
        self.assertFalse(services.plus_recente("n'importe quoi", "0.0.1"))

    def test_sections_ignore_non_publie_et_liens(self):
        s = services.sections(journal(suivante(2), suivante(1)))
        self.assertEqual([x["version"] for x in s], [suivante(2), suivante(1), VERSION])
        self.assertNotIn("pas encore là", s[0]["texte"])
        self.assertNotIn("example.com/compare", s[-1]["texte"])
        self.assertEqual(s[0]["date"], "2027-01-01")

    @override_settings(PSA_SOURCE_URL="https://github.com/exemple/psa", PSA_MISES_A_JOUR_JOURNAL="")
    def test_source_deduite_du_depot_github(self):
        self.assertEqual(services.source_journal(Reglage(source="")),
                         "https://raw.githubusercontent.com/exemple/psa/HEAD/CHANGELOG.md")
        self.assertEqual(services.source_journal(Reglage(source="https://x.example/CHANGELOG.md")),
                         "https://x.example/CHANGELOG.md")

    def test_rechercher_garde_les_versions_plus_recentes(self):
        with mock.patch.object(services, "_telecharger", return_value=journal(suivante(1), suivante(2))):
            nouvelles = services.rechercher()
        self.assertEqual([n["version"] for n in nouvelles], [suivante(2), suivante(1)])
        r = Reglage.obtenir()
        self.assertEqual(r.derniere["version"], suivante(2))
        self.assertEqual(r.erreur, "")

    def test_rechercher_note_l_erreur(self):
        with mock.patch.object(services, "_telecharger", side_effect=services.ErreurMiseAJour("injoignable")):
            with self.assertRaises(services.ErreurMiseAJour):
                services.rechercher()
        self.assertEqual(Reglage.obtenir().erreur, "injoignable")

    def test_html_du_journal_nettoye(self):
        html = services.en_html("## Titre\n\n<script>alert(1)</script> [lien](javascript:alert(1)) "
                                "<img src=x onerror=alert(1)> **gras**")
        self.assertNotIn("<script", html)
        self.assertNotIn("onerror", html)
        self.assertNotIn("javascript:", html)
        self.assertIn("<strong>gras</strong>", html)
        self.assertIn("<h4>Titre</h4>", html)

    @override_settings(PSA_SOURCE_URL="https://github.com/exemple/psa")
    def test_liens_relatifs_vers_le_depot(self):
        html = services.en_html("voir [le guide](docs/mises-a-jour.md), [ancre](#x) et [site](https://a.example)")
        self.assertIn('href="https://github.com/exemple/psa/blob/HEAD/docs/mises-a-jour.md"', html)
        self.assertIn('href="#x"', html)
        self.assertIn('href="https://a.example"', html)

    def test_adresse_non_http_refusee(self):
        with self.assertRaises(services.ErreurMiseAJour):
            services._telecharger("file:///etc/passwd")


class EcranTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("admin", "admin@example.com", "x")
        cls.agent = User.objects.create_user("agent", password="x", is_staff=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def _disponible(self):
        with mock.patch.object(services, "_telecharger", return_value=journal(suivante(1))):
            services.rechercher()

    def _webhook(self, url="https://deploie.example/api/v1/deploy?uuid=abc", jeton="sEcReT-123"):
        r = Reglage.obtenir()
        r.webhook, r.jeton = url, jeton
        r.save()

    def test_reserve_aux_administrateurs(self):
        self.client.force_login(self.agent)
        self.assertNotEqual(self.client.get(reverse("mises_a_jour")).status_code, 200)
        self.assertNotEqual(self.client.post(reverse("mises_a_jour_maintenant")).status_code, 200)

    def test_page_vide_puis_nouveautes_et_pastille(self):
        page = self.client.get(reverse("mises_a_jour")).content.decode()
        self.assertIn("Rechercher des mises à jour", page)
        with mock.patch.object(services, "_telecharger", return_value=journal(suivante(1))):
            r = self.client.post(reverse("mises_a_jour_verifier"), follow=True)
        page = r.content.decode()
        self.assertIn(f"Version {suivante(1)}", page)
        self.assertIn(f"<strong>{suivante(1)}</strong>", page)
        self.assertIn(f'<span class="compte" title="Version {suivante(1)} disponible">{suivante(1)}</span>', page)

    def test_get_sur_rechercher_revient_a_la_page(self):
        """Adresse ouverte à la main ou retour de connexion : jamais de page blanche 405."""
        r = self.client.get(reverse("mises_a_jour_verifier"))
        self.assertRedirects(r, reverse("mises_a_jour"))

    def test_panne_imprevue_affichee(self):
        with mock.patch.object(services, "_telecharger", side_effect=RuntimeError("boum")), \
                self.assertLogs("mises_a_jour.views", "ERROR"):
            r = self.client.post(reverse("mises_a_jour_verifier"), follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "La recherche des mises à jour a échoué")

    def test_echeance_globale(self):
        import time
        with mock.patch.object(services, "ECHEANCE", 0.2), \
                mock.patch.object(services._ouvreur, "open", side_effect=lambda *a, **k: time.sleep(1)):
            r = self.client.post(reverse("mises_a_jour_verifier"), follow=True)
        self.assertContains(r, "Pas de réponse au bout de")

    def test_a_jour(self):
        with mock.patch.object(services, "_telecharger", return_value=journal()):
            r = self.client.post(reverse("mises_a_jour_verifier"), follow=True)
        self.assertContains(r, "Vigie PSA est à jour")

    def test_bouton_sur_le_journal_des_versions(self):
        self.assertContains(self.client.get(reverse("aide_journal")), reverse("mises_a_jour_verifier"))
        self.client.force_login(self.agent)
        self.assertNotContains(self.client.get(reverse("aide_journal")), reverse("mises_a_jour_verifier"))

    def test_webhook_chiffre_et_jamais_reaffiche(self):
        r = self.client.post(reverse("mises_a_jour_reglages"), {
            "webhook": "https://deploie.example/api/v1/deploy?uuid=abc", "methode": "POST",
            "entete": "Authorization", "jeton": "sEcReT-123", "source": ""}, follow=True)
        self.assertContains(r, "Réglages des mises à jour enregistrés")
        reglage = Reglage.obtenir()
        self.assertNotIn("sEcReT", reglage.jeton_chiffre)
        self.assertNotIn("uuid=abc", reglage.webhook_chiffre)
        self.assertEqual(reglage.jeton, "sEcReT-123")
        page = self.client.get(reverse("mises_a_jour")).content.decode()
        self.assertNotIn("sEcReT", page)
        self.assertNotIn("uuid=abc", page)
        self.assertIn("deploie.example", page)
        # Champs vides : valeurs gardées ; case « effacer » : tout part.
        self.client.post(reverse("mises_a_jour_reglages"), {"methode": "GET", "entete": "Authorization", "source": ""})
        self.assertEqual(Reglage.obtenir().jeton, "sEcReT-123")
        self.client.post(reverse("mises_a_jour_reglages"), {"methode": "GET", "entete": "Authorization", "source": "",
                                                            "effacer": "on"})
        self.assertEqual(Reglage.obtenir().webhook, "")

    def test_programmer_exige_webhook_et_nouvelle_version(self):
        quand = (timezone.localtime() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("mises_a_jour_programmer"), {"quand": quand}, follow=True)
        self.assertContains(r, "Réglez d&#x27;abord le webhook")
        self._webhook()
        r = self.client.post(reverse("mises_a_jour_programmer"), {"quand": quand}, follow=True)
        self.assertContains(r, "Aucune nouvelle version")
        self.assertFalse(Deploiement.objects.exists())

    def test_programmer_puis_reprogrammer_puis_annuler(self):
        self._webhook()
        self._disponible()
        quand = (timezone.localtime() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("mises_a_jour_programmer"), {"quand": quand}, follow=True)
        self.assertContains(r, "programmé le")
        self.client.post(reverse("mises_a_jour_programmer"), {"quand": quand})
        self.assertEqual(Deploiement.objects.filter(statut="programme").count(), 1)
        self.assertEqual(Deploiement.objects.filter(statut="annule").count(), 1)
        d = Deploiement.objects.get(statut="programme")
        self.assertEqual((d.version_depart, d.version_cible), (VERSION, suivante(1)))
        self.client.post(reverse("mises_a_jour_annuler", args=[d.pk]))
        d.refresh_from_db()
        self.assertEqual(d.statut, "annule")

    def test_heure_passee_refusee(self):
        self._webhook()
        self._disponible()
        quand = (timezone.localtime() - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
        r = self.client.post(reverse("mises_a_jour_programmer"), {"quand": quand})
        self.assertContains(r, "déjà passée")
        self.assertFalse(Deploiement.objects.exists())

    def test_deployer_maintenant_appelle_le_webhook(self):
        self._webhook()
        self._disponible()
        with mock.patch.object(services._ouvreur, "open", return_value=Reponse()) as appel:
            r = self.client.post(reverse("mises_a_jour_maintenant"), follow=True)
        self.assertContains(r, "lancé")
        requete = appel.call_args.args[0]
        self.assertEqual(requete.get_method(), "POST")
        self.assertEqual(requete.full_url, "https://deploie.example/api/v1/deploy?uuid=abc")
        self.assertEqual(requete.get_header("Authorization"), "Bearer sEcReT-123")
        self.assertIn(suivante(1).encode(), requete.data)
        d = Deploiement.objects.get()
        self.assertEqual((d.statut, d.code_http), ("lance", 200))

    def test_relancer_apres_un_lancement_sans_resultat(self):
        self._webhook()
        self._disponible()
        recent = Deploiement.objects.create(version_cible=suivante(1), version_depart=VERSION, prevu_le=timezone.now(),
                                            statut="lance", lance_le=timezone.now() - timedelta(minutes=2))
        with mock.patch.object(services._ouvreur, "open", return_value=Reponse()) as appel:
            r = self.client.post(reverse("mises_a_jour_maintenant"), follow=True)
        self.assertContains(r, "attendez quelques minutes")
        self.assertEqual(appel.call_count, 0)
        Deploiement.objects.filter(pk=recent.pk).update(lance_le=timezone.now() - timedelta(minutes=15))
        with mock.patch.object(services._ouvreur, "open", return_value=Reponse()) as appel:
            self.client.post(reverse("mises_a_jour_maintenant"))
        self.assertEqual(appel.call_count, 1)
        recent.refresh_from_db()
        self.assertEqual(recent.statut, "a_verifier")
        self.assertEqual(Deploiement.objects.exclude(pk=recent.pk).get().statut, "lance")

    def test_webhook_en_echec(self):
        import urllib.error
        self._webhook()
        self._disponible()
        erreur = urllib.error.HTTPError("https://deploie.example", 401, "Unauthorized", {}, None)
        with mock.patch.object(services._ouvreur, "open", side_effect=erreur):
            r = self.client.post(reverse("mises_a_jour_maintenant"), follow=True)
        self.assertContains(r, "401")
        self.assertEqual(Deploiement.objects.get().statut, "echec")


class TacheTests(TestCase):
    def setUp(self):
        r = Reglage.obtenir()
        r.webhook, r.jeton, r.entete, r.methode = "https://hote.example/hooks/psa", "abc", "X-Jeton", "GET"
        r.verifie_le = timezone.now()
        r.nouveautes = [{"version": suivante(1), "date": "", "texte": ""}]
        r.save()

    def _commande(self):
        call_command("mises_a_jour", stdout=StringIO(), stderr=StringIO())

    def test_lance_le_deploiement_echu_une_seule_fois(self):
        futur = Deploiement.objects.create(version_cible=suivante(1), version_depart=VERSION,
                                           prevu_le=timezone.now() + timedelta(hours=1))
        echu = Deploiement.objects.create(version_cible=suivante(1), version_depart=VERSION,
                                          prevu_le=timezone.now() - timedelta(minutes=1))
        with mock.patch.object(services._ouvreur, "open", return_value=Reponse()) as appel:
            self._commande()
            self._commande()
        self.assertEqual(appel.call_count, 1)
        requete = appel.call_args.args[0]
        self.assertEqual(requete.get_method(), "GET")
        self.assertIsNone(requete.data)
        self.assertEqual(requete.get_header("X-jeton"), "abc")
        echu.refresh_from_db()
        futur.refresh_from_db()
        self.assertEqual(echu.statut, "lance")
        self.assertEqual(futur.statut, "programme")

    def test_version_en_ligne_confirme_le_deploiement(self):
        d = Deploiement.objects.create(version_cible=VERSION, version_depart="0.9.0", statut="lance",
                                       prevu_le=timezone.now(), lance_le=timezone.now())
        Reglage.objects.filter(pk=1).update(nouveautes=[{"version": VERSION, "date": "", "texte": ""}])
        self._commande()
        d.refresh_from_db()
        self.assertEqual(d.statut, "installe")
        self.assertEqual(Reglage.obtenir().nouveautes, [])

    def test_sans_nouvelle_version_au_bout_d_une_heure(self):
        d = Deploiement.objects.create(version_cible=suivante(1), version_depart=VERSION, statut="en_cours",
                                       prevu_le=timezone.now(), lance_le=timezone.now() - timedelta(minutes=61))
        self._commande()
        d.refresh_from_db()
        self.assertEqual(d.statut, "a_verifier")

    def test_a_verifier_devient_installe_quand_la_version_arrive_plus_tard(self):
        commun = dict(statut="a_verifier", prevu_le=timezone.now(), lance_le=timezone.now() - timedelta(days=1))
        comprise = Deploiement.objects.create(version_cible="0.9.1", version_depart="0.9.0", **commun)
        absente = Deploiement.objects.create(version_cible=suivante(1), version_depart=VERSION, **commun)
        self._commande()
        comprise.refresh_from_db()
        absente.refresh_from_db()
        self.assertEqual(comprise.statut, "installe")
        self.assertIn(VERSION, comprise.message)
        self.assertEqual(absente.statut, "a_verifier")

    def test_recherche_quotidienne(self):
        Reglage.objects.filter(pk=1).update(verifie_le=timezone.now() - timedelta(days=2))
        with mock.patch.object(services, "_telecharger", return_value=journal(suivante(3))) as lu:
            self._commande()
            self._commande()
        self.assertEqual(lu.call_count, 1)
        self.assertEqual(Reglage.obtenir().derniere["version"], suivante(3))
