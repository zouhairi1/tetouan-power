import csv
import io
from datetime import datetime

from django import forms

COLONNES = ["datetime", "zone1", "zone2", "zone3"]
TAILLE_MAX = 5_000_000                                   # environ deux ans de mesures toutes les 10 minutes


class ImportForm(forms.Form):
    """Verifie le fichier CSV du client et le transforme en lignes pour l'API."""

    fichier = forms.FileField(label="Fichier CSV", widget=forms.FileInput({"accept": ".csv"}))

    def clean_fichier(self):
        fichier = self.cleaned_data["fichier"]
        if fichier.size > TAILLE_MAX:
            raise forms.ValidationError("Le fichier dépasse 5 Mo. Envoyez-le en plusieurs parties.")
        try:
            texte = fichier.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("Le fichier doit être enregistré en CSV UTF-8.") from None
        separateur = ";" if ";" in texte.partition("\n")[0] else ","      # Excel en francais ecrit des points-virgules
        lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
        manquantes = [c for c in COLONNES if c not in (lecteur.fieldnames or [])]
        if manquantes:
            raise forms.ValidationError(f"Colonne absente : {', '.join(manquantes)}.")
        lignes = []
        for ligne in lecteur:
            try:
                valeurs = {z: float(ligne[z].replace(",", ".")) for z in COLONNES[1:]}
                if not all(0 < v <= 1_000_000 for v in valeurs.values()):
                    raise ValueError
                lignes.append({"horodatage": datetime.fromisoformat(ligne["datetime"].strip()).isoformat(), **valeurs})
            except (ValueError, AttributeError):
                raise forms.ValidationError(f"Ligne {lecteur.line_num} : date ou consommation incorrecte.") from None
        if not lignes:
            raise forms.ValidationError("Le fichier ne contient aucune mesure.")
        return lignes
