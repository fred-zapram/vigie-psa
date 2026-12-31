"""Signature des mails : automatique, composée dans l'éditeur ou code HTML collé, réglée boîte par boîte."""
from django.core import mail
from django.urls import reverse

from commercial.models import Activite
from envois import boites, signature
from envois.models import BoiteEnvoi, Envoi

from .test_boites import Base, boite

PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
CODE = ('<html><head><style>.n{color:#002395}</style></head><body onload="x()"><table cellpadding="4"><tr>'
        '<td><img src="https://exemple.fr/logo.png" width="80"></td><td class="n"><b>{nom}</b><br>Exemple<br>'
        '<a href="https://exemple.fr">exemple.fr</a></td></tr></table><script>alert(1)</script></body></html>')


class Nettoyage(Base):
    def test_mise_en_page_gardee_scripts_retires(self):
        propre = signature.nettoyer(CODE)
        self.assertIn('cellpadding="4"', propre)
        self.assertIn('src="https://exemple.fr/logo.png"', propre)
        self.assertRegex(propre, r'<td style="color: ?#002395')
        for interdit in ("script", "alert", "onload", "<style"):
            self.assertNotIn(interdit, propre)

    def test_data_reserve_aux_images(self):
        propre = signature.nettoyer(f'<a href="data:text/html,x">a</a><img src="data:image/svg+xml;base64,{PIXEL}">'
                                    f'<img src="data:image/png;base64,{PIXEL}"><a href="javascript:x">b</a>')
        self.assertEqual(propre.count("data:"), 1)
        self.assertIn("data:image/png", propre)
        self.assertNotIn("javascript", propre)

    def test_image_du_poste_retiree_et_signalee(self):
        code = '<p>Camille</p><img src="cid:logo"><img src="file:///logo.png">'
        propre = signature.nettoyer(code)
        self.assertNotIn("<img", propre)
        self.assertTrue(signature.images_perdues(code, propre))

    def test_brouillon_deja_signe(self):
        self.assertTrue(signature.deja_signe("Bonjour,\n\nMerci.\n\nC. Martin\nExemple\n01 02 03 04 05", self.camille))
        self.assertFalse(signature.deja_signe("Bonjour,\n\nMerci à la Martinière.\n\nÀ bientôt,", self.camille))


class Reglage(Base):
    def setUp(self):
        super().setUp()
        self.boite = boite("camille@exemple.fr", self.camille)
        self.url = reverse("boite_perso", args=[self.boite.pk])

    def poster(self, **champs):
        r = self.client.post(self.url, {"adresse": "camille@exemple.fr", "nom": "", **champs}, follow=True)
        self.boite.refresh_from_db()
        return r

    def test_html_nettoye_a_l_enregistrement(self):
        self.poster(signature_format="html", signature_html=CODE)
        self.assertEqual(self.boite.signature_format, "html")
        self.assertIn("{nom}", self.boite.signature_html)
        self.assertNotIn("script", self.boite.signature_html)
        self.assertEqual(self.boite.mot_de_passe, "secret-boite")
        # Repasser en texte garde le code pour pouvoir y revenir.
        self.poster(signature_format="editeur", signature_editeur="<b>Camille</b><script>x</script>")
        self.assertEqual((self.boite.signature, "table" in self.boite.signature_html), ("<b>Camille</b>", True))

    def test_signature_vide_refusee(self):
        self.assertContains(self.poster(signature_format="editeur", signature_editeur="<div><br></div>"), "Écrire la signature")
        self.assertContains(self.poster(signature_format="html", signature_html="<script>x</script>"), "ni texte ni image")
        self.assertEqual(self.boite.signature_format, "auto")

    def test_image_perdue_signalee(self):
        r = self.poster(signature_format="html", signature_html='<p>Camille</p><img src="cid:logo">')
        self.assertContains(r, "images de la signature ont été retirées")

    def test_apercu_nettoye(self):
        r = self.client.post(reverse("signature_apercu"), {"html": CODE})
        self.assertIn("<b>Camille Martin</b>", r.json()["html"])
        self.assertNotIn("script", r.json()["html"])
        self.assertEqual(self.client.get(reverse("signature_apercu")).status_code, 405)


class Envois(Base):
    def setUp(self):
        super().setUp()
        self.relance = Activite.objects.create(type="mail", objet="Relancer", client=self.pro)
        self.url = reverse("relance_ecrire", args=[self.relance.pk])

    def envoyer(self, b, **champs):
        self.client.post(self.url, {"de": str(b.pk), "a": "compta@duval.fr", "objet": "o",
                                    "message": "Bonjour <Julie>,\n\nBien cordialement,", "signature": "on", **champs})
        return mail.outbox[0]

    def test_html_en_deux_versions_avec_image_integree(self):
        code = signature.nettoyer(CODE) + f'<img src="data:image/png;base64,{PIXEL}">'
        m = self.envoyer(boite("contact@exemple.fr", personnes=[self.camille], signature_format="html", signature_html=code))
        self.assertTrue(m.body.startswith("Bonjour <Julie>,\n\nBien cordialement,\nCamille Martin\nExemple"))
        corps_html, genre = m.alternatives[0]
        self.assertEqual(genre, "text/html")
        self.assertIn("Bonjour &lt;Julie&gt;,", corps_html)
        self.assertIn("<b>Camille Martin</b>", corps_html)
        self.assertNotIn("data:", corps_html)
        cid = m.attachments[0]["Content-ID"]
        self.assertIn(f'src="cid:{cid[1:-1]}"', corps_html)
        self.assertIn(b"multipart/alternative", m.message().as_bytes())
        self.assertIn("Camille Martin", Envoi.objects.get().corps)

    def test_nom_echappe_dans_le_html(self):
        self.camille.last_name = "<i>Martin</i>"
        b = boites.Boite(cle="", adresse="", signature_format="html", signature="<p>{nom}</p>")
        self.assertIn("&lt;i&gt;Martin", signature.rendre(self.camille, b)[1])

    def test_signature_de_l_editeur(self):
        code = signature.nettoyer('<div><b><font color="#002395" size="5">{nom}</font></b></div><div>Service commercial</div>')
        m = self.envoyer(boite("contact@exemple.fr", personnes=[self.camille], signature_format="editeur",
                               signature_editeur=code))
        self.assertTrue(m.body.endswith("Bien cordialement,\nCamille Martin\nService commercial"))
        self.assertIn('size="5">Camille Martin</font></b>', m.alternatives[0][0])

    def test_editeur_sans_javascript_garde_les_lignes(self):
        self.assertEqual(signature.nettoyer("{nom}\nService & cie"), "{nom}<br>Service &amp; cie")

    def test_automatique_et_sans_signature(self):
        b = boite("contact@exemple.fr", personnes=[self.camille])
        m = self.envoyer(b)
        self.assertTrue(m.body.endswith("Bien cordialement,\nCamille Martin\nExemple\ncontact@exemple.fr"))
        Activite.objects.update(fait=False)
        self.envoyer(b, signature="")
        self.assertTrue(mail.outbox[1].body.endswith("Bien cordialement,"))

    def test_ecran_montre_la_signature_de_chaque_boite(self):
        boite("contact@exemple.fr", personnes=[self.camille], signature_format="editeur", signature_editeur="<p>Équipe {nom}</p>")
        page = self.client.get(self.url)
        self.assertContains(page, "Équipe Camille Martin")
        self.assertContains(page, 'data-signature="serveur" hidden')
        self.assertTrue(page.context["form"].initial["signature"])
        self.assertNotIn("Camille", page.context["form"].initial["message"])

    def test_brouillon_signe_n_est_pas_signe_deux_fois(self):
        self.relance.resultat = "Objet : Merci\n\nBonjour,\n\nMerci !\n\nCamille Martin\nExemple"
        self.relance.save()
        self.assertFalse(self.client.get(self.url).context["form"].initial["signature"])
        self.assertEqual(BoiteEnvoi.objects.count(), 0)
