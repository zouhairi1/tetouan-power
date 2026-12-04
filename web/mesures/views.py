from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.urls import reverse_lazy
from django.views.generic import FormView

from previsions.services import ServiceIndisponible, envoyer_mesures

from .forms import ImportForm


class Importer(UserPassesTestMixin, FormView):
    """Le client remplace la demonstration par ses propres mesures. Reserve a l'equipe."""

    template_name = "mesures/importer.html"
    form_class = ImportForm
    success_url = reverse_lazy("importer")

    def test_func(self):
        return self.request.user.is_staff

    def form_valid(self, form):
        lignes = form.cleaned_data["fichier"]
        try:
            envoyer_mesures(lignes)
        except ServiceIndisponible as e:
            form.add_error(None, str(e))
            return self.form_invalid(form)
        s = "s" if len(lignes) > 1 else ""
        messages.success(self.request, f"{len(lignes)} mesure{s} importée{s}.")
        return super().form_valid(form)
