from django.views.generic import TemplateView

from . import services


class Modele(TemplateView):
    template_name = "supervision/modele.html"

    def get_context_data(self, **kwargs):
        comparaison = services.comparaison()
        return super().get_context_data(version=services.version(), influences=services.influences(),
                                        derive=services.derive(), comparaison=comparaison,
                                        zones=services.par_zone(comparaison), **kwargs)
