from django.urls import path

from . import views

urlpatterns = [
    path("<int:pk>/ecrire/", views.relance, name="relance_ecrire"),
]
