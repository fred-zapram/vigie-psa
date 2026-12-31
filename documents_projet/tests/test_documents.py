"""Documents de projet : création, plan, coûts du devis, images, PDF déposé, droits."""
import io
import shutil
import tempfile
from decimal import Decimal
from unittest import mock, skipUnless

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.test import TestCase, override_settings

from annexes.latex import compilateur
from clients.models import Client
from commercial.models import Etape, LigneProposition, Opportunite, Proposition
from documents_projet import latex, rendu
from documents_projet.models import DocumentProjet, ImageDocument, ModeleDocument
from documents_projet.modeles_depart import CHAPITRES, MODELES
from droits.models import GroupeAuthentik
from projets.models import Projet

PDF = b"%PDF-1.4 essai"


def image(format_="PNG"):
    from PIL import Image
    sortie = io.BytesIO()
    Image.new("RGB", (40, 30), "#0044aa").save(sortie, format_)
    return sortie.getvalue()


@override_settings(NEXTCLOUD_URL="")
class Base(TestCase):
    def setUp(self):
        dossier = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        reglage = override_settings(MEDIA_ROOT=dossier)
        reglage.enable()
        self.addCleanup(reglage.disable)
        self.camille = self.compte("camille", "Sales")
        self.client.force_login(self.camille)
        self.ferme = Client.objects.create(nom="Ferme des Trois Chênes", statut="client")
        affaire = Opportunite.objects.create(client=self.ferme, intitule="Parc", etape=Etape.objects.first())
        self.devis = Proposition.objects.create(opportunite=affaire, objet="Parc")
        LigneProposition.objects.create(proposition=self.devis, libelle="Installation & réglages", quantite=2,
                                        prix_unitaire=Decimal("450"))
        self.projet = Projet.objects.create(client=self.ferme, nom="Parc")

    def compte(self, nom, groupe):
        u = User.objects.create_user(nom, password="x", is_staff=True, first_name=nom.title(), last_name="Test")
        GroupeAuthentik.objects.get_or_create(nom=groupe)[0].membres.add(u)
        return u

    def document(self, modele="Proposition courte", **champs):
        doc = DocumentProjet.objects.create(client=self.ferme, titre="Gestion de parc", auteur=self.camille,
                                            modele=ModeleDocument.objects.get(nom=modele), **champs)
        doc.appliquer_modele()
        return doc

    def pret(self, **champs):
        """Un document sans rien à compléter."""
        doc = self.document(**champs)
        doc.sections.exclude(cle="couts").update(contenu="Texte.")
        return doc


class CreationTests(Base):
    def test_six_chapitrages(self):
        self.assertEqual(list(ModeleDocument.objects.values_list("nom", flat=True)), [m["nom"] for m in MODELES])
        r = self.client.get(f"/documents/nouveau/{self.ferme.pk}/?devis={self.devis.pk}")
        self.assertContains(r, "Étude de modernisation du SI")
        self.assertContains(r, f'<option value="{self.devis.pk}" selected>')

    def test_creer_met_le_texte_d_exemple_en_place(self):
        m = ModeleDocument.objects.get(nom="Gestion moderne de parc")
        r = self.client.post(f"/documents/nouveau/{self.ferme.pk}/", {
            "titre": "Parc 2027", "tlp": "green", "auteur": self.camille.pk, "devis": self.devis.pk, "modele": m.pk})
        doc = DocumentProjet.objects.get()
        self.assertRedirects(r, f"/documents/{doc.pk}/")
        self.assertEqual(doc.sections.count(), m.sections.count())
        besoins = doc.sections.get(cle="besoins").contenu
        self.assertIn("Ferme des Trois Chênes a sollicité", besoins)
        self.assertNotIn("{", besoins)

    def test_devis_d_un_autre_client_refuse(self):
        autre = Client.objects.create(nom="Autre", statut="client")
        r = self.client.post(f"/documents/nouveau/{autre.pk}/", {"titre": "X", "tlp": "amber", "devis": self.devis.pk})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(DocumentProjet.objects.exists())

    def test_page_blanche(self):
        r = self.client.post(f"/documents/nouveau/{self.ferme.pk}/", {"titre": "X", "tlp": "amber", "modele": ""})
        doc = DocumentProjet.objects.get()
        self.assertRedirects(r, f"/documents/{doc.pk}/plan/")
        self.client.post(f"/documents/{doc.pk}/plan/", {"geste": "ajouter:partie"})
        self.client.post(f"/documents/{doc.pk}/plan/", {"geste": "bloc", "bloc": "etat"})
        self.assertEqual([(s.partie, s.chapitre, s.titre) for s in doc.sections.all()],
                         [("", "Nouveau chapitre", ""), ("", "État des lieux", "Situation actuelle"),
                          ("", "État des lieux", "Besoins exprimés")])

    def test_le_client_garde_ses_documents(self):
        self.document()
        self.assertIn("1 document de projet", self.ferme.pieces_liees())
        with self.assertRaises(ProtectedError):
            Client.objects.filter(pk=self.ferme.pk).delete()


class PlanTests(Base):
    def test_gestes_et_corbeille(self):
        doc = self.document("Audit du SI")
        url = f"/documents/{doc.pk}/plan/"
        r = self.client.get(url)
        self.assertNotContains(r, "Ajouter une partie")
        self.assertContains(r, f'href="/documents/{doc.pk}/?section=')
        s = doc.sections.get(cle="methode")
        self.client.post(url, {"geste": f"renommer:chapitre:{s.pk}", "nom": "Cadre"})
        self.client.post(url, {"geste": f"descendre:chapitre:{s.pk}"})
        self.assertEqual(list(dict.fromkeys(doc.sections.values_list("chapitre", flat=True)))[:2], ["Constats", "Cadre"])
        self.client.post(url, {"geste": f"supprimer:section:{s.pk}"})
        retiree = doc.corbeille.get()
        self.assertEqual(retiree.supprimee_par, self.camille)
        self.client.post(url, {"geste": f"restaurer::{retiree.pk}"})
        self.assertIn("Audit réalisé", doc.sections.get(cle="methode").contenu)

    def test_tous_les_chapitres_types_s_ajoutent_deux_fois(self):
        doc = self.document()
        for code in [*CHAPITRES, *CHAPITRES]:
            self.client.post(f"/documents/{doc.pk}/plan/", {"geste": "bloc", "bloc": code})
        self.assertEqual(doc.sections.count(), 4 + 2 * sum(len(c[2]) for c in CHAPITRES.values()))

    def test_en_faire_un_modele_sans_les_textes(self):
        doc = self.pret()
        self.client.post(f"/documents/{doc.pk}/plan/", {"action": "enregistrer_modele", "nom": "Maison"})
        m = ModeleDocument.objects.get(nom="Maison")
        self.assertEqual(m.sections.count(), 4)
        self.assertFalse(m.sections.filter(contenu="Texte.").exists())
        self.assertEqual(self.client.get(f"/documents/modeles/{m.pk}/").status_code, 200)
        s = m.sections.first()
        self.assertContains(self.client.get(f"/documents/modeles/{m.pk}/"), f"/documents/modeles/{m.pk}/section/{s.pk}/")
        self.assertEqual(self.client.get(f"/documents/modeles/{m.pk}/section/{s.pk}/").status_code, 200)
        self.client.post(f"/documents/modeles/{m.pk}/reglages/", {"supprimer": "1"})
        self.assertEqual(self.client.get("/documents/modeles/").status_code, 200)
        self.assertEqual(ModeleDocument.objects.count(), 6)


class ContenuTypeTests(Base):
    def test_modifier_depuis_les_reglages(self):
        self.camille.is_superuser = True
        self.camille.save()
        r = self.client.get("/reglages/")
        self.assertContains(r, 'href="/documents/modeles/"')
        self.assertContains(r, 'href="/documentation/modeles/"')
        m = ModeleDocument.objects.get(nom="Proposition courte")
        s = m.sections.first()
        url = f"/documents/modeles/{m.pk}/section/{s.pk}/"
        self.assertRedirects(self.client.post(url, {"aide": "", "contenu": "Bonjour {client}\n\n{{couts}}\n\n<script>"}), url)
        r = self.client.get(url)
        self.assertContains(r, "Coûts du devis</mark>")
        self.assertNotContains(r, "<p><script>")
        self.assertIn("Bonjour " + self.ferme.nom, self.document().sections.get(cle=s.cle).contenu)

    def test_section_d_un_autre_modele(self):
        a, b = ModeleDocument.objects.all()[:2]
        self.assertEqual(self.client.get(f"/documents/modeles/{a.pk}/section/{b.sections.first().pk}/").status_code, 404)


class RedactionTests(Base):
    def test_enregistrer_section_et_resume(self):
        doc = self.document()
        s = doc.sections.first()
        self.client.post(f"/documents/{doc.pk}/", {"section": s.pk, "contenu": "**Gras** <script>"})
        self.assertContains(self.client.get(f"/documents/{doc.pk}/?section={s.pk}"), "<b>Gras</b> &lt;script&gt;")
        self.client.post(f"/documents/{doc.pk}/", {"section": "resume", "contenu": "En bref"})
        doc.refresh_from_db()
        self.assertEqual(doc.resume, "En bref")

    def test_section_retiree_entre_temps_ne_perd_pas_le_texte(self):
        doc = self.document()
        r = self.client.post(f"/documents/{doc.pk}/", {"section": "99999", "contenu": "Mon long texte"})
        self.assertContains(r, "Mon long texte", status_code=409)

    def test_couts_du_devis(self):
        doc = self.document(devis=self.devis)
        s = doc.sections.get(cle="couts")
        self.assertContains(self.client.get(f"/documents/{doc.pk}/?section={s.pk}"), "Installation &amp; réglages")
        self.assertIn(r"Installation \& réglages", latex.tex(doc))
        doc.devis = None
        self.assertTrue(rendu.manques(s.contenu, None, ()))
        self.assertIn("Reliez un devis", rendu.html(s.contenu, doc))

    def test_nouvelle_version_du_devis_suivie(self):
        doc = self.document(devis=self.devis)
        v2 = Proposition.objects.create(opportunite=self.devis.opportunite)
        doc.refresh_from_db()
        self.assertEqual(doc.devis, v2)

    def test_aucun_secret(self):
        md = "Mot de passe : {{secret:box_admin}}"
        doc = self.document()
        self.assertNotIn("importpassword", rendu.tex(md, doc, {}))
        self.assertTrue(rendu.manques(md, None, ()))

    def test_longue_zone_a_completer_coupee_en_plusieurs_cadres(self):
        source = rendu.tex("[[" + "mot " * 40 + "fin]]", self.document(), {})
        self.assertGreater(source.count(r"\acompleter{"), 4)

    def test_marque_dans_un_bloc_de_code_laissee_telle_quelle(self):
        self.assertEqual([g for g, _v in rendu.morceaux("```\n{{couts}}\n```\n{{couts}}")], ["texte", "couts"])

    def test_images(self):
        doc = self.document()
        url = f"/documents/{doc.pk}/images/"
        for format_, mime in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/png")):
            r = self.client.post(url, {"image": SimpleUploadedFile("Vue_{d'en}semble.png", image(format_))})
            i = doc.images.last()
            self.assertEqual((i.type_mime, r.json()["marque"]), (mime, i.marque))
        self.assertEqual(rendu.images_citees(i.marque), [i.pk])
        self.assertIn(f"/documents/{doc.pk}/images/{i.pk}/", rendu.html(i.marque, doc))
        self.assertEqual(self.client.get(f"{url}{i.pk}/")["Content-Type"], "image/png")
        self.assertEqual(self.client.post(url, {"image": SimpleUploadedFile("x.png", b"<svg/>")}).status_code, 400)
        self.assertEqual(self.client.post(url).status_code, 400)

    def test_image_d_un_autre_document_introuvable(self):
        a, b = self.document(), self.document()
        i = ImageDocument.objects.create(document=a, nom="x", contenu=image(), type_mime="image/png")
        self.assertEqual(self.client.get(f"/documents/{b.pk}/images/{i.pk}/").status_code, 404)
        self.assertIn("Image retirée", rendu.html(i.marque, b))


class PdfTests(Base):
    def deposer(self, doc):
        with mock.patch("documents_projet.latex.latex.compiler", return_value=PDF) as compiler:
            self.client.post(f"/documents/{doc.pk}/pdf/deposer/")
        return compiler

    def test_versions_deposees_dans_le_dossier_du_client(self):
        doc = self.pret(devis=self.devis)
        self.assertIn(",final]", self.deposer(doc).call_args.args[0])
        self.deposer(doc)
        dossier = self.ferme.dossier_nextcloud.rstrip("/")
        self.assertEqual([e.fichier.name for e in doc.exports.all()],
                         [f"{dossier}/Projets/{self.devis.numero}/Gestion de parc - v{n}.pdf" for n in (2, 1)])
        r = self.client.get(f"/documents/versions/{doc.exports.first().pk}/")
        self.assertEqual((r.content, r["Cache-Control"]), (PDF, "no-store"))
        self.assertContains(self.client.get(f"/documents/{doc.pk}/pdf/"), "Gestion de parc - v2.pdf")

    def test_sans_devis_directement_sous_projets(self):
        doc = self.pret()
        doc.sections.filter(cle="couts").update(contenu="")
        doc.titre = "Parc : étape 1/2"
        doc.save()
        source = self.deposer(doc).call_args.args[0]
        self.assertNotIn(r"\chapter{Coûts}", source)
        self.assertEqual(doc.exports.get().fichier.name,
                         f"{self.ferme.dossier_nextcloud.rstrip('/')}/Projets/Parc étape 1 2 - v1.pdf")

    def test_zone_a_completer_bloque_la_version_finale_pas_le_brouillon(self):
        doc = self.document()
        self.deposer(doc).assert_not_called()
        self.assertFalse(doc.exports.exists())
        with mock.patch("documents_projet.latex.latex.compiler", return_value=PDF):
            r = self.client.post(f"/documents/{doc.pk}/pdf/brouillon/")
        self.assertEqual(r.content, PDF)
        self.assertFalse(doc.exports.exists())

    def test_texte_sous_un_chapitre_remonte_d_un_niveau(self):
        doc = self.document()
        doc.sections.filter(cle="besoins").update(contenu="## Un\n\n### Deux")
        source = latex.tex(doc)
        self.assertIn(r"\section{Un}", source)
        self.assertIn(r"\subsection{Deux}", source)

    @skipUnless(compilateur(), "XeLaTeX absent")
    def test_compilation_reelle_de_chaque_chapitrage(self):
        for m in MODELES:
            with self.subTest(m["nom"]):
                doc = self.document(m["nom"], devis=self.devis, resume="Résumé & [[suite]]")
                i = ImageDocument.objects.create(document=doc, nom="Schéma", contenu=image(), type_mime="image/png")
                s = doc.sections.first()
                s.contenu += "\n\n" + i.marque
                s.save()
                self.assertTrue(latex.pdf(doc).startswith(b"%PDF"))


class DroitsTests(Base):
    def test_ni_commerce_ni_projet(self):
        doc = self.document()
        self.client.force_login(self.compte("dominique", "Office"))
        for url in (f"/documents/{doc.pk}/", "/documents/modeles/", f"/documents/nouveau/{self.ferme.pk}/",
                    f"/documents/{doc.pk}/pdf/tex/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertNotContains(self.client.get(f"/clients/{self.ferme.pk}/"), "Documents de projet")

    def test_projet_sans_commerce_ne_voit_pas_les_montants(self):
        doc = self.pret(devis=self.devis, projet=self.projet)
        self.deposer = PdfTests.deposer.__get__(self)
        self.deposer(doc)
        self.client.force_login(self.compte("alex", "IT"))
        s = doc.sections.get(cle="couts")
        self.assertNotContains(self.client.get(f"/documents/{doc.pk}/?section={s.pk}"), "900,00")
        for url in (f"/documents/{doc.pk}/pdf/tex/", f"/documents/versions/{doc.exports.get().pk}/"):
            self.assertRedirects(self.client.get(url), f"/documents/{doc.pk}/pdf/")
        self.assertNotContains(self.client.get(f"/documents/{doc.pk}/reglages/"), 'name="devis"')
        self.client.post(f"/documents/{doc.pk}/reglages/", {"titre": "Nouveau titre", "tlp": "amber"})
        doc.refresh_from_db()
        self.assertEqual((doc.titre, doc.devis), ("Nouveau titre", self.devis))

    def test_visible_depuis_le_client_le_devis_et_le_projet(self):
        doc = self.document(devis=self.devis, projet=self.projet)
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        for url in (f"/clients/{self.ferme.pk}/", f"/propositions/{self.devis.pk}/", f"/projets/{self.projet.pk}/"):
            self.assertContains(self.client.get(url), f'href="/documents/{doc.pk}/"')

    def test_supprimer_garde_les_pdf(self):
        doc = self.pret(devis=self.devis)
        PdfTests.deposer(self, doc)
        fichier = doc.exports.get().fichier
        self.client.post(f"/documents/{doc.pk}/reglages/", {"supprimer": "1"})
        self.assertFalse(DocumentProjet.objects.exists())
        self.assertTrue(fichier.storage.exists(fichier.name))

    def test_portail_client_sans_acces(self):
        doc = self.document()
        self.client.force_login(User.objects.create_user("contact", password="x"))
        self.assertEqual(self.client.get(f"/documents/{doc.pk}/").status_code, 302)
