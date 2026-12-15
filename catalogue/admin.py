from django.contrib import admin

from .models import Article, CategorieCarbone, PrixAchat


class PrixAchatEnLigne(admin.TabularInline):
    model = PrixAchat
    extra = 0
    can_delete = False
    readonly_fields = ("date", "prix", "devise", "fournisseur", "source", "libelle", "par")
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("reference", "libelle", "type", "marque", "prix_vente_ht", "unite", "actif")
    list_filter = ("type", "actif", "recurrent", "unite")
    search_fields = ("reference", "libelle", "marque", "reference_fabricant", "ean", "fournisseur")
    inlines = [PrixAchatEnLigne]


@admin.register(CategorieCarbone)
class CategorieCarboneAdmin(admin.ModelAdmin):
    list_display = ("nom", "facteur", "base", "source")
    search_fields = ("nom",)
