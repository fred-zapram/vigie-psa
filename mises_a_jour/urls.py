from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.page, name="mises_a_jour"),
    path("rechercher/", v.verifier, name="mises_a_jour_verifier"),
    path("programmer/", v.programmer, name="mises_a_jour_programmer"),
    path("maintenant/", v.maintenant, name="mises_a_jour_maintenant"),
    path("<int:pk>/annuler/", v.annuler, name="mises_a_jour_annuler"),
    path("reglages/", v.reglages, name="mises_a_jour_reglages"),
]
