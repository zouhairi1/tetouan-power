from django.urls import path

from .views import Modele

urlpatterns = [path("", Modele.as_view(), name="modele")]
