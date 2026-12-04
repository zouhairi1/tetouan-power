from urllib.parse import urlencode

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse


class Zone(models.TextChoices):
    VILLE = "ville", "Toute la ville"
    ZONE1 = "zone1", "Zone 1"
    ZONE2 = "zone2", "Zone 2"
    ZONE3 = "zone3", "Zone 3"


class Prevision(models.Model):
    """Une prevision enregistree par un operateur. Avec une hypothese, c'est un scenario."""

    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="previsions", editable=False)
    creee_le = models.DateTimeField("enregistrée le", auto_now_add=True)
    nom = models.CharField(max_length=60)
    zone = models.CharField(max_length=5, choices=Zone, default=Zone.VILLE)
    jour = models.DateField("journée")
    ecart_hier = models.FloatField("consommation de la veille (%)", default=0,
                                   validators=[MinValueValidator(-30), MaxValueValidator(30)])
    jour_ferie = models.BooleanField("jour férié", default=False)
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
        return bool(self.ecart_hier or self.jour_ferie)

    def get_absolute_url(self):
        parametres = {"zone": self.zone, "jour": self.jour.isoformat()}
        if not self.est_scenario:
            return f"{reverse('aujourdhui')}?{urlencode(parametres)}"
        parametres["ecart_hier"] = f"{self.ecart_hier:g}"
        if self.jour_ferie:
            parametres["jour_ferie"] = "on"
        return f"{reverse('simulateur')}?{urlencode(parametres)}"
