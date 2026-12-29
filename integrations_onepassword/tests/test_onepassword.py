"""Connecteur 1Password : SDK simulé (aucun appel réseau)."""
import os
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from clients.models import Client
from documentation import onepassword as doc_op
from integrations.execution import lancer, tester
from integrations.models import Integration, LienExterne
from integrations.registre import connecteur
from integrations_onepassword import coffres, nomenclature, sdk
from integrations_onepassword.signaux import creer_si_besoin

JETON = {"INTEGRATION_ONEPASSWORD_JETON": "ops_jeton-de-test"}


class FauxOp:
    """Le strict nécessaire du module `onepassword` pour les tests."""
    READ_ITEMS, REVEAL_ITEM_PASSWORD, UPDATE_ITEM_HISTORY = 1, 2, 4
    CREATE_ITEMS, UPDATE_ITEMS, ARCHIVE_ITEMS, DELETE_ITEMS = 8, 16, 32, 64
    ItemCategory = SimpleNamespace(SECURENOTE="SecureNote", PASSWORD="Password")
    ItemFieldType = SimpleNamespace(CONCEALED="Concealed")

    @staticmethod
    def VaultCreateParams(**kw):
        return SimpleNamespace(**kw)

    @staticmethod
    def GroupAccess(**kw):
        return SimpleNamespace(**kw)

    @staticmethod
    def ItemCreateParams(**kw):
        kw.setdefault("fields", [])
        return SimpleNamespace(**kw)

    @staticmethod
    def ItemField(**kw):
        return SimpleNamespace(**kw)


class Faux1Password:
    def __init__(self, coffres=(), refuser_groupe=False, panne=False):
        self.coffres = [SimpleNamespace(id=i, title=t) for i, t in coffres]
        self.items = {}
        self.droits = []
        self.refuser_groupe = refuser_groupe
        self.panne = panne
        self.vaults = SimpleNamespace(list=self._lister, create=self._creer, grant_group_permissions=self._donner)
        self.items_api = SimpleNamespace(create=self._element, list=self._elements, get=self._lire)

    async def _lister(self):
        if self.panne:
            raise RuntimeError("connection refused")
        return list(self.coffres)

    async def _creer(self, params):
        v = SimpleNamespace(id=f"v{len(self.coffres) + 1}", title=params.title, description=params.description,
                            admins=params.allow_admins_access)
        self.coffres.append(v)
        return v

    async def _donner(self, vault_id, acces):
        if self.refuser_groupe:
            raise RuntimeError("permission denied")
        self.droits.append((vault_id, acces[0].group_id, acces[0].permissions))

    async def _element(self, params):
        e = SimpleNamespace(id=f"i{len(self.items) + 1}", category=params.category, websites=[], **{
            k: getattr(params, k) for k in ("title", "vault_id", "fields", "tags")})
        e.notes = getattr(params, "notes", "")
        self.items[e.id] = e
        return e

    async def _elements(self, vault_id):
        return [e for e in self.items.values() if e.vault_id == vault_id]

    async def _lire(self, vault_id, item_id):
        return self.items[item_id]

    def client(self):
        return SimpleNamespace(vaults=self.vaults, items=self.items_api)


def simuler(faux):
    def appeler(jeton, fonction):
        import asyncio
        try:
            return asyncio.run(fonction(faux.client(), FauxOp))
        except sdk.Erreur1Password:
            raise
        except Exception as e:  # noqa: BLE001
            raise sdk.Erreur1Password(sdk.traduire(e)) from e
    return mock.patch.object(sdk, "appeler", appeler)


@mock.patch.dict(os.environ, JETON)
class CoffresTests(TestCase):
    def setUp(self):
        self.integration = Integration.objects.create(code="onepassword", active=True, reglages={
            "groupe_id": "grp-tech", "droits": "edition", "acces_admins": True, "elements_depart": True})
        self.admin = User.objects.create_user("admin", password="x", is_staff=True, is_superuser=True)
        self.client.force_login(self.admin)

    def nouveau(self, nom="Menuiserie Duval", statut="client", categorie=""):
        with self.captureOnCommitCallbacks(execute=True):
            return Client.objects.create(nom=nom, statut=statut, categorie=categorie)

    def test_creation_du_client_cree_le_coffre(self):
        faux = Faux1Password()
        with simuler(faux):
            c = self.nouveau()
        self.assertEqual([v.title for v in faux.coffres], [f"{c.code_client} - Menuiserie Duval"])
        self.assertTrue(faux.coffres[0].admins)
        self.assertEqual(faux.droits, [("v1", "grp-tech", 1 | 2 | 4 | 8 | 16)])
        titres = sorted(e.title for e in faux.items.values())
        self.assertEqual(titres, sorted([nomenclature.TITRE_LISEZ_MOI,
                                         f"Vigie PSA - DMG {c.code_client}-IDs", f"Vigie PSA - PDF {c.code_client}-IDs"]))
        mdp = [e.fields[0].value for e in faux.items.values() if e.fields]
        self.assertEqual(len(mdp), 2)
        self.assertNotEqual(mdp[0], mdp[1])
        self.assertTrue(all(len(m) == 32 for m in mdp))
        lien = coffres.lien(c)
        self.assertEqual((lien.id_externe, lien.donnees["etat"]), ("v1", "cree"))

    def test_prospect_attend_le_statut_client(self):
        faux = Faux1Password()
        with simuler(faux):
            c = self.nouveau(statut="prospect")
            self.assertEqual(faux.coffres, [])
            c.statut = "client"
            with self.captureOnCommitCallbacks(execute=True):
                c.save()
        self.assertEqual(len(faux.coffres), 1)

    def test_particulier_a_un_coffre_par_defaut(self):
        faux = Faux1Password()
        with simuler(faux):
            self.nouveau("DURAND Marie", categorie="particulier")
        self.assertEqual(len(faux.coffres), 1)

    def test_particulier_sans_coffre_automatique(self):
        self.integration.reglages.update(sans_particuliers=True, creer_existants=True)
        self.integration.save()
        faux = Faux1Password()
        with simuler(faux):
            c = self.nouveau("DURAND Marie", categorie="particulier")
            lancer(connecteur("onepassword"), "coffres")
            self.assertEqual(faux.coffres, [])
            self.assertIsNone(coffres.lien(c))
            r = self.client.get(f"/clients/{c.pk}/infrastructure/")
            self.assertContains(r, "Pas de coffre automatique pour les particuliers")
            self.assertContains(r, "Créer le coffre")
            self.client.post(f"/integrations/onepassword/clients/{c.pk}/coffre/")  # à la demande
            self.assertEqual([v.title for v in faux.coffres], [f"{c.code_client} - DURAND Marie"])
            self.nouveau()  # un professionnel garde son coffre automatique
        self.assertEqual(len(faux.coffres), 2)

    def test_coffre_existant_retrouve_sans_doublon(self):
        c = Client.objects.create(nom="Duval", statut="prospect")
        faux = Faux1Password(coffres=[("vx", f"{c.code_client} - Ancien nom")])
        with simuler(faux):
            c.statut = "client"
            with self.captureOnCommitCallbacks(execute=True):
                c.save()
        self.assertEqual(len(faux.coffres), 1)
        self.assertEqual(coffres.lien(c).id_externe, "vx")
        self.assertEqual(coffres.lien(c).donnees["etat"], "retrouve")

    def test_panne_met_en_attente_puis_synchro_reprend(self):
        faux = Faux1Password(panne=True)
        with simuler(faux):
            c = self.nouveau()
        lien = coffres.lien(c)
        self.assertTrue(lien.id_externe.startswith(coffres.ATTENTE))
        faux.panne = False
        with simuler(faux):
            j = lancer(connecteur("onepassword"), "coffres")
        self.assertEqual((j.statut, j.crees), ("ok", 1))
        self.assertEqual(coffres.lien(c).id_externe, "v1")

    def test_synchro_ne_cree_pas_pour_les_anciens_sans_la_case(self):
        Client.objects.create(nom="Ancien", statut="client")  # avant activation : pas de coffre
        LienExterne.objects.all().delete()
        faux = Faux1Password()
        with simuler(faux):
            lancer(connecteur("onepassword"), "coffres")
            self.assertEqual(faux.coffres, [])
            self.integration.reglages["creer_existants"] = True
            self.integration.save()
            lancer(connecteur("onepassword"), "coffres")
        self.assertEqual(len(faux.coffres), 1)

    def test_groupe_refuse_le_coffre_reste_cree(self):
        faux = Faux1Password(refuser_groupe=True)
        with simuler(faux):
            c = self.nouveau()
        lien = coffres.lien(c)
        self.assertEqual(lien.id_externe, "v1")
        self.assertIn("Accès du groupe non donné", lien.donnees["avertissements"][0])

    def test_connecteur_desactive_ne_fait_rien(self):
        self.integration.active = False
        self.integration.save()
        faux = Faux1Password()
        with simuler(faux):
            self.nouveau()
        self.assertEqual(faux.coffres, [])

    def test_bouton_de_la_fiche_client(self):
        faux = Faux1Password(panne=True)
        with simuler(faux):
            c = self.nouveau()
            faux.panne = False
            r = self.client.post(f"/integrations/onepassword/clients/{c.pk}/coffre/")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(coffres.lien(c).id_externe, "v1")
        r = self.client.get(f"/clients/{c.pk}/infrastructure/")
        self.assertContains(r, "Coffre 1Password")
        self.assertContains(r, f"{c.code_client} - Menuiserie Duval")

    def test_test_de_connexion(self):
        with simuler(Faux1Password(coffres=[("a", "A"), ("b", "B")])):
            ok, message = tester(connecteur("onepassword"))
        self.assertTrue(ok)
        self.assertIn("2 coffre", message)

    def test_page_nomenclature(self):
        r = self.client.get("/integrations/onepassword/")
        self.assertContains(r, "Réseau - Wi-Fi Invités")
        self.assertContains(r, "psa/reseau")
        self.assertContains(r, "{{secret:Réseau - Wi-Fi Bureau}}")

    def test_lecture_par_le_compte_de_service(self):
        faux = Faux1Password()
        with simuler(faux):
            c = self.nouveau()
            self.assertFalse(doc_op._compte_de_service())
            self.integration.reglages["lecture_secrets"] = True
            self.integration.save()
            self.assertTrue(doc_op.actif())
            elements = {e.cle: e for e in doc_op.elements(f"{c.code_client} - Menuiserie Duval")}
            e = elements[f"Vigie PSA - DMG {c.code_client}-IDs"]
            self.assertEqual(len(doc_op.valeur(e.coffre_id, e.id)), 32)
            with self.assertRaises(doc_op.ErreurConnect):
                doc_op.elements("CU9999-9999 - Inconnu")


class NomenclatureTests(TestCase):
    def test_titres(self):
        self.assertEqual(nomenclature.titre("Poste", "PC-ANTOINE", "Admin local"), "Poste - PC-ANTOINE - Admin local")
        self.assertEqual(nomenclature.titre("M365", "Admin global"), "M365 - Admin global")
        self.assertEqual(nomenclature.domaine_de("Réseau - Wi-Fi").etiquette, "psa/reseau")
        self.assertIsNone(nomenclature.domaine_de("nas_admin"))
        self.assertEqual(nomenclature.noms_copie_pdf("X-IDs"),
                         ["Vigie PSA - PDF X-IDs", "Zapram - PDF X-IDs", "pdf_X-IDs", "Vigie PSA - DMG X-IDs", "Zapram - DMG X-IDs", "dmg_X-IDs"])

    def test_sans_client_pas_d_erreur(self):
        creer_si_besoin(999999)  # client inexistant, connecteur absent : silencieux
