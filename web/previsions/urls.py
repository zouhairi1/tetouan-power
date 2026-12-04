from django.urls import path

from . import views

urlpatterns = [
    path("", views.Aujourdhui.as_view(), name="aujourdhui"),
    path("simulateur/", views.Simulateur.as_view(), name="simulateur"),
    path("simulateur/calcul/", views.calculer, name="calculer"),
    path("historique/", views.Historique.as_view(), name="historique"),
    path("historique/enregistrer/", views.Enregistrer.as_view(), name="enregistrer"),
    path("historique/export.csv", views.exporter, name="exporter"),
]
