from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.accueil, name="aide"),
    path("versions/", v.journal, name="aide_journal"),
    path("<path:chemin>/", v.article, name="aide_guide"),
]
