"""Tests du site. L'API est remplacee par une fausse reponse : pas besoin de la demarrer.
Lancer depuis le dossier web : python manage.py test
"""
from unittest.mock import Mock, patch

import requests
from django.contrib.auth.models import User
from django.test import TestCase

from .models import Prevision

POINTS = [{"heure": f"{i // 6:02d}:{i % 6}0", "prevision_kw": 30000 + i, "reel_kw": 31000 + i,
           "temperature": 25.0, "rayonnement": 0.0} for i in range(144)]
REPONSE = {"jour": "2017-08-24", "premier_jour": "2017-08-01", "dernier_jour": "2017-08-31", "marge_kw": 3853.7,
           "points": POINTS, "version_modele": "4", "id_requete": "abc12345"}
SCENARIO = {"nom": "Soirée fraîche", "jour": "2017-08-24", "ecart_temperature": -8, "ecart_humidite": 0, "ecart_vent": 0}


def api(code=200, **suite):
    return patch("previsions.services.requests.post",
                 **(suite or {"return_value": Mock(status_code=code, ok=code == 200, json=lambda: REPONSE)}))


class SiteTest(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("operateur"))

    def test_connexion_obligatoire(self):
        self.client.logout()
        for page in ("/", "/simulateur/", "/simulateur/calcul/", "/historique/", "/historique/export.csv", "/modele/"):
            self.assertRedirects(self.client.get(page), f"/connexion/?next={page}")

    def test_aujourdhui_affiche_le_pic(self):
        with api():
            self.assertContains(self.client.get("/?jour=2017-08-24"), "Pic prévu à 23 h 50")

    def test_api_arretee_donne_un_message(self):
        with api(side_effect=requests.ConnectionError):
            self.assertContains(self.client.get("/"), "ne répond pas", status_code=503)

    def test_enregistrer_un_scenario(self):
        with api():
            self.client.post("/historique/enregistrer/", SCENARIO)
        p = Prevision.objects.get()
        self.assertEqual((p.pic_kw, p.pic_heure, p.id_requete, p.auteur.username), (30143, "23:50", "abc12345", "operateur"))
        self.assertTrue(p.est_scenario)

    def test_reglage_hors_limites_refuse_sans_appeler_l_api(self):
        with api() as appel:
            self.client.post("/historique/enregistrer/", {**SCENARIO, "ecart_temperature": 80})
            self.assertEqual(self.client.get("/simulateur/calcul/", {**SCENARIO, "ecart_temperature": 80}).status_code, 422)
        appel.assert_not_called()
        self.assertFalse(Prevision.objects.exists())

    def test_filtre_et_export(self):
        with api():
            self.client.post("/historique/enregistrer/", SCENARIO)
            self.client.post("/historique/enregistrer/", {**SCENARIO, "nom": "=Normale", "ecart_temperature": 0})
        page = self.client.get("/historique/?genre=scenario")
        self.assertEqual([p.nom for p in page.context["previsions"]], ["Soirée fraîche"])
        self.assertIn("'=Normale", self.client.get("/historique/export.csv").content.decode())

    def test_modele_et_admin(self):
        self.assertContains(self.client.get("/modele/"), "erreur moyenne")
        self.assertEqual(self.client.get("/admin/previsions/prevision/").status_code, 200)
