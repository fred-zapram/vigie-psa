from django.urls import path

from . import views as v

urlpatterns = [
    path("nouveau/<int:client>/", v.nouveau, name="document_nouveau"),
    path("modeles/", v.modeles, name="document_modeles"),
    path("modeles/<int:pk>/", v.modele, name="document_modele"),
    path("modeles/<int:pk>/reglages/", v.modele_reglages, name="document_modele_reglages"),
    path("modeles/<int:pk>/section/<int:section>/", v.modele_section, name="document_modele_section"),
    path("versions/<int:pk>/", v.version, name="document_version"),
    path("<int:pk>/", v.edition, name="document"),
    path("<int:pk>/plan/", v.plan, name="document_plan"),
    path("<int:pk>/reglages/", v.reglages, name="document_reglages"),
    path("<int:pk>/pdf/", v.pdf, name="document_pdf"),
    path("<int:pk>/pdf/brouillon/", v.brouillon, name="document_brouillon"),
    path("<int:pk>/pdf/tex/", v.source, name="document_tex"),
    path("<int:pk>/pdf/deposer/", v.deposer, name="document_deposer"),
    path("<int:pk>/images/", v.image_ajouter, name="document_image_ajouter"),
    path("<int:pk>/images/<int:image>/", v.image, name="document_image"),
]
