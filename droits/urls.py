from django.urls import path

from . import utilisateurs as u
from . import views as v

urlpatterns = [
    path("", v.reglages, name="reglages"),
    path("droits/", v.droits, name="droits"),
    path("droits/synchroniser/", v.synchroniser_vue, name="droits_synchroniser"),
    path("droits/groupe/", v.groupe_creer, name="droits_groupe_creer"),
    path("utilisateurs/", u.liste, name="utilisateurs"),
    path("utilisateurs/inviter/", u.inviter, name="utilisateur_inviter"),
    path("utilisateurs/<int:pk>/", u.fiche, name="utilisateur"),
    path("utilisateurs/<int:pk>/action/", u.action, name="utilisateur_action"),
]
