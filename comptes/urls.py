from django.urls import path

from . import profil as p
from . import views as v

urlpatterns = [
    path("connexion/", v.Connexion.as_view(), name="connexion"),
    path("connexion/verification/", v.verification, name="connexion_verification"),
    path("connexion/verification/cle/options/", v.verification_cle_options, name="connexion_cle_options"),
    path("connexion/verification/cle/", v.verification_cle, name="connexion_cle"),
    path("connexion/mot-de-passe-oublie/", v.oubli, name="mot_de_passe_oublie"),
    path("connexion/mot-de-passe-oublie/envoye/", v.oubli_envoye, name="mot_de_passe_oublie_envoye"),
    path("connexion/nouveau-mot-de-passe/<uidb64>/<token>/", v.NouveauMotDePasse.as_view(),
         name="mot_de_passe_nouveau"),
    path("connexion/lien/", v.lien_demander, name="lien_connexion"),
    path("connexion/lien/envoye/", v.lien_envoye, name="lien_connexion_envoye"),
    path("connexion/lien/<str:jeton>/", v.lien_ouvrir, name="lien_connexion_ouvrir"),
    path("preferences/profil/", p.profil, name="profil"),
    path("preferences/profil/photo/", p.profil_photo, name="profil_photo"),
    path("preferences/photo/<int:pk>/", p.photo, name="photo_profil"),
    path("preferences/securite/", v.securite, name="securite"),
    path("preferences/securite/activer/", v.mfa_activer, name="securite_mfa_activer"),
    path("preferences/securite/codes/", v.mfa_codes, name="securite_mfa_codes"),
    path("preferences/securite/confirmer/", v.confirmer, name="securite_confirmer"),
    path("preferences/securite/cle/options/", v.cle_options, name="securite_cle_options"),
    path("preferences/securite/cle/", v.cle_ajouter, name="securite_cle_ajouter"),
    path("preferences/securite/<str:type_>/<int:pk>/retirer/", v.methode_retirer, name="securite_methode_retirer"),
    path("preferences/securite/<str:type_>/<int:pk>/renommer/", v.methode_renommer, name="securite_methode_renommer"),
]
