from django.contrib import admin

from .models import Prevision


@admin.register(Prevision)
class PrevisionAdmin(admin.ModelAdmin):
    list_display = ["nom", "zone", "jour", "pic_kw", "pic_heure", "version_modele", "auteur", "creee_le"]
    list_filter = ["zone", "auteur", "version_modele", "jour"]
    search_fields = ["nom", "id_requete"]
    readonly_fields = ["auteur", "pic_kw", "pic_heure", "version_modele", "id_requete", "creee_le"]

    def has_add_permission(self, request):               # une prevision vient toujours de l'API
        return False
