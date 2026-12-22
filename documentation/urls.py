from django.urls import path

from . import views as v, vues_plan as p

urlpatterns = [
    path("", v.liste, name="doc_liste"),
    path("journal/", v.journal, name="doc_journal"),
    path("modeles/", p.modeles, name="doc_modeles"),
    path("modeles/<int:pk>/", p.modele, name="doc_modele"),
    path("modeles/<int:pk>/reglages/", p.modele_reglages, name="doc_modele_reglages"),
    path("modeles/<int:pk>/section/<int:section>/", p.modele_section, name="doc_modele_section"),
    path("<int:pk>/", v.edition, name="doc_edition"),
    path("<int:pk>/a-completer/", v.a_completer, name="doc_a_completer"),
    path("<int:pk>/plan/", p.plan_client, name="doc_plan"),
    path("<int:pk>/secrets/", v.secrets, name="doc_secrets"),
    path("<int:pk>/secrets/<str:element_id>/", v.lire_secret, name="doc_lire_secret"),
    path("<int:pk>/generer/", v.generer, name="doc_generer"),
    path("<int:pk>/deposer/", v.deposer, name="doc_deposer"),
    path("<int:pk>/pdf-sans-secrets/", v.pdf_sans_secrets, name="doc_pdf_sans_secrets"),
    path("<int:pk>/pdf/", v.pdf, name="doc_pdf"),
    path("<int:pk>/reglages/", v.reglages, name="doc_reglages"),
]
