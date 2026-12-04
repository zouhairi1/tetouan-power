from django import forms
from django.db.models import Q

from .models import Prevision

SANS_ECART = Q(ecart_temperature=0, ecart_humidite=0, ecart_vent=0)


class PrevisionForm(forms.ModelForm):
    """Les bornes viennent du modele : elles ne sont ecrites qu'une fois."""

    class Meta:
        model = Prevision
        fields = ["nom", "jour", "ecart_temperature", "ecart_humidite", "ecart_vent"]


class MeteoForm(PrevisionForm):
    """Memes champs et memes bornes, sans le nom : pour calculer sans enregistrer."""

    class Meta(PrevisionForm.Meta):
        fields = ["jour", "ecart_temperature", "ecart_humidite", "ecart_vent"]


class FiltreForm(forms.Form):
    GENRES = [("", "Tout"), ("prevision", "Prévisions"), ("scenario", "Scénarios")]
    genre = forms.ChoiceField(label="Afficher", choices=GENRES, required=False)
    du = forms.DateField(label="Enregistrées du", required=False, widget=forms.DateInput({"type": "date"}))
    au = forms.DateField(label="au", required=False, widget=forms.DateInput({"type": "date"}))

    def filtrer(self, previsions):
        if not self.is_valid():
            return previsions
        d = self.cleaned_data
        if d["genre"] == "prevision":
            previsions = previsions.filter(SANS_ECART)
        elif d["genre"] == "scenario":
            previsions = previsions.exclude(SANS_ECART)
        if d["du"]:
            previsions = previsions.filter(creee_le__date__gte=d["du"])
        if d["au"]:
            previsions = previsions.filter(creee_le__date__lte=d["au"])
        return previsions
