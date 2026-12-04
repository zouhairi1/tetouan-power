from django import forms
from django.db.models import Q

from .models import Prevision

SANS_HYPOTHESE = Q(ecart_hier=0, jour_ferie=False)


class PrevisionForm(forms.ModelForm):
    """Les bornes viennent du modele : elles ne sont ecrites qu'une fois."""

    class Meta:
        model = Prevision
        fields = ["nom", "zone", "jour", "ecart_hier", "jour_ferie"]


class ScenarioForm(PrevisionForm):
    """Memes champs et memes bornes, sans le nom : pour calculer sans enregistrer."""

    class Meta(PrevisionForm.Meta):
        fields = ["zone", "jour", "ecart_hier", "jour_ferie"]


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
            previsions = previsions.filter(SANS_HYPOTHESE)
        elif d["genre"] == "scenario":
            previsions = previsions.exclude(SANS_HYPOTHESE)
        if d["du"]:
            previsions = previsions.filter(creee_le__date__gte=d["du"])
        if d["au"]:
            previsions = previsions.filter(creee_le__date__lte=d["au"])
        return previsions
