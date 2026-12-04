from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

BON = "datetime;zone1;zone2;zone3\n2026-12-01 00:00;31250,5;19480;17900\n"


class ImportTest(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user("chef", is_staff=True))

    def envoyer(self, texte):
        with patch("previsions.services.requests.post", return_value=Mock(status_code=200, ok=True)) as appel:
            return self.client.post("/donnees/", {"fichier": SimpleUploadedFile("m.csv", texte.encode())}, follow=True), appel

    def test_fichier_excel_francais(self):                # points-virgules et virgules decimales
        page, appel = self.envoyer(BON)
        self.assertContains(page, "1 mesure importée")
        self.assertEqual(appel.call_args.kwargs["json"]["mesures"][0],
                         {"horodatage": "2026-12-01T00:00:00", "zone1": 31250.5, "zone2": 19480.0, "zone3": 17900.0})

    def test_fichier_incorrect_explique_et_rien_envoye(self):
        for texte, message in [("a,b\n1,2\n", "Colonne absente"), (BON.replace("19480", "-3"), "Ligne 2"),
                               (BON.splitlines()[0], "aucune mesure")]:
            page, appel = self.envoyer(texte)
            self.assertContains(page, message)
            appel.assert_not_called()

    def test_reserve_a_l_equipe(self):
        self.client.force_login(User.objects.create_user("operateur"))
        self.assertEqual(self.client.get("/donnees/").status_code, 403)
