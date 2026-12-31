from django.contrib import admin

from .models import DocumentProjet, ExportDocument, ModeleDocument


@admin.register(ModeleDocument)
class ModeleDocumentAdmin(admin.ModelAdmin):
    list_display = ["nom", "pour_qui", "tlp", "actif", "ordre"]
    list_editable = ["ordre"]


@admin.register(DocumentProjet)
class DocumentProjetAdmin(admin.ModelAdmin):
    list_display = ["titre", "client", "tlp", "devis", "projet", "modifie_le"]
    search_fields = ["titre", "client__nom"]
    raw_id_fields = ["client", "devis", "projet"]


@admin.register(ExportDocument)
class ExportDocumentAdmin(admin.ModelAdmin):
    list_display = ["document", "version", "tlp", "cree_le", "cree_par"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
