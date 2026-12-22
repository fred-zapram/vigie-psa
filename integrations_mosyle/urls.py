from django.urls import path

from . import views

urlpatterns = [
    path("cles/", views.cles_clients, name="mosyle_cles"),
    path("cles/relire/", views.relire_cles, name="mosyle_cles_relire"),
    path("cles/<int:pk>/tester/", views.tester_cle, name="mosyle_cle_tester"),
    path("cles/<int:pk>/relier/", views.relier_cle, name="mosyle_cle_relier"),
    path("clients/<int:pk>/lien/", views.lien, name="mosyle_lien"),
    path("clients/<int:pk>/synchroniser/", views.synchroniser_client, name="mosyle_synchroniser"),
]
