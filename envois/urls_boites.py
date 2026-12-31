from django.urls import path

from . import views

urlpatterns = [
    path("reglages/boites-envoi/", views.boites_partagees, name="boites_envoi"),
    path("reglages/boites-envoi/nouvelle/", views.boite_partagee, name="boite_envoi_nouvelle"),
    path("reglages/boites-envoi/<int:pk>/", views.boite_partagee, name="boite_envoi"),
    path("preferences/boites-envoi/nouvelle/", views.boite_personnelle, name="boite_perso_nouvelle"),
    path("preferences/boites-envoi/<int:pk>/", views.boite_personnelle, name="boite_perso"),
    path("preferences/boites-envoi/signature/", views.signature_apercu, name="signature_apercu"),
]
