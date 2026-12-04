from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse


class Prevision(models.Model):
    """Une prevision enregistree par un operateur. Avec un ecart de meteo, c'est un scenario."""

    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="previsions", editable=False)
    creee_le = models.DateTimeField("enregistrée le", auto_now_add=True)
    nom = models.CharField(max_length=60)
    jour = models.DateField("journée")
    ecart_temperature = models.FloatField("température (°C)", default=0,
                                          validators=[MinValueValidator(-15), MaxValueValidator(15)])
    ecart_humidite = models.FloatField("humidité (points)", default=0,
                                       validators=[MinValueValidator(-40), MaxValueValidator(40)])
    ecart_vent = models.FloatField("vent (m/s)", default=0,
                                   validators=[MinValueValidator(-5), MaxValueValidator(10)])
    pic_kw = models.FloatField("pic (kW)", editable=False)
    pic_heure = models.CharField("heure du pic", max_length=5, editable=False)
    version_modele = models.CharField("version du modèle", max_length=20, editable=False)
    id_requete = models.CharField("référence API", max_length=16, editable=False)   # la meme que dans le journal

    class Meta:
        verbose_name = "prévision"
        ordering = ["-creee_le"]

    def __str__(self):
        return f"{self.nom} ({self.jour:%d/%m/%Y})"

    @property
    def est_scenario(self):
        return bool(self.ecart_temperature or self.ecart_humidite or self.ecart_vent)

    def get_absolute_url(self):
        if not self.est_scenario:
            return f"{reverse('aujourdhui')}?jour={self.jour:%Y-%m-%d}"
        return (f"{reverse('simulateur')}?jour={self.jour:%Y-%m-%d}&ecart_temperature={self.ecart_temperature}"
                f"&ecart_humidite={self.ecart_humidite}&ecart_vent={self.ecart_vent}")
