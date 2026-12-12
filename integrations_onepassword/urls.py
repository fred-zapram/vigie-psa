from django.urls import path

from . import views

urlpatterns = [
    path("", views.nomenclature, name="onepassword_nomenclature"),
    path("clients/<int:pk>/coffre/", views.creer_coffre, name="onepassword_creer_coffre"),
]
