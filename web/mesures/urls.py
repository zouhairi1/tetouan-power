from django.urls import path

from .views import Importer

urlpatterns = [path("", Importer.as_view(), name="importer")]
