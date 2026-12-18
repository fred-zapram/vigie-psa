from django.urls import path

from . import reglages as r

urlpatterns = [
    path("categories/", r.categories, name="reglages_categories"),
    path("categories/<int:pk>/", r.categories, name="reglages_categorie"),
    path("categories/<int:pk>/activer/", r.basculer, name="reglages_categorie_activer"),
    path("categories/<int:pk>/supprimer/", r.supprimer, name="reglages_categorie_supprimer"),
]
