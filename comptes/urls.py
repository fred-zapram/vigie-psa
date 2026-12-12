from django.urls import path

from . import views as v

urlpatterns = [
    path("connexion/", v.Connexion.as_view(), name="connexion"),
    path("connexion/verification/", v.verification, name="connexion_verification"),
    path("connexion/mot-de-passe-oublie/", v.oubli, name="mot_de_passe_oublie"),
    path("connexion/mot-de-passe-oublie/envoye/", v.oubli_envoye, name="mot_de_passe_oublie_envoye"),
    path("connexion/nouveau-mot-de-passe/<uidb64>/<token>/", v.NouveauMotDePasse.as_view(),
         name="mot_de_passe_nouveau"),
    path("connexion/lien/", v.lien_demander, name="lien_connexion"),
    path("connexion/lien/envoye/", v.lien_envoye, name="lien_connexion_envoye"),
    path("connexion/lien/<str:jeton>/", v.lien_ouvrir, name="lien_connexion_ouvrir"),
    path("preferences/securite/", v.securite, name="securite"),
    path("preferences/securite/activer/", v.mfa_activer, name="securite_mfa_activer"),
    path("preferences/securite/codes/", v.mfa_codes, name="securite_mfa_codes"),
    path("preferences/securite/desactiver/", v.mfa_desactiver, name="securite_mfa_desactiver"),
]
