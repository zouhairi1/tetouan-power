from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path

urlpatterns = [
    path("", include("previsions.urls")),
    path("modele/", include("supervision.urls")),
    path("donnees/", include("mesures.urls")),
    path("connexion/", auth.LoginView.as_view(redirect_authenticated_user=True), name="connexion"),
    path("deconnexion/", auth.LogoutView.as_view(), name="deconnexion"),
    path("admin/", admin.site.urls),
]
