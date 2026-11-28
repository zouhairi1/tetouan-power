"""Tests automatiques de l'API (TP 10) : TestClient demarre l'application en memoire, sans serveur.
Lancer depuis le dossier tetouan-power : python -m pytest -q
"""
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)
ETE = {"horodatage": "2017-07-15T14:30:00", "temperature": 31.5, "humidity": 45.0,
       "wind_speed": 4.9, "general_diffuse_flows": 700.0, "diffuse_flows": 120.0}


def test_health():                                       # le service repond et le modele est charge
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["modele_charge"]


def test_prevision_ete():                                # cas nominal : une valeur plausible en kW
    r = client.post("/v1/predict", json=ETE)
    assert r.status_code == 200
    kw = r.json()["consommation_kw"]
    assert 10_000 < kw < 60_000                          # consommation de la zone 1 en 2017 : 13 900 a 52 200 kW
    assert r.json()["zone"] == "zone1"


def test_temperature_hors_bornes():                      # validation : borne
    assert client.post("/v1/predict", json=dict(ETE, temperature=80)).status_code == 422


def test_champ_manquant():                               # validation : champ obligatoire
    corps = {k: v for k, v in ETE.items() if k != "humidity"}
    assert client.post("/v1/predict", json=corps).status_code == 422


def test_champ_inconnu():                                # validation : rien de plus que le contrat
    assert client.post("/v1/predict", json=dict(ETE, zone="zone2")).status_code == 422


def test_date_invalide():                                # validation : format de date
    assert client.post("/v1/predict", json=dict(ETE, horodatage="hier")).status_code == 422
