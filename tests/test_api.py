"""Tests automatiques de l'API (TP 10) : TestClient demarre l'application en memoire, sans serveur.
Lancer depuis le dossier tetouan-power : python -m pytest -q
"""
import os

os.environ["API_KEY"] = "cle-de-test"                    # cle factice, jamais la vraie (.env)
os.environ["LIMITE_PAR_MINUTE"] = "1000"

from fastapi.testclient import TestClient                # noqa: E402

import api.main as main                                  # noqa: E402

client = TestClient(main.app)
CLE = {"X-API-Key": "cle-de-test"}
ETE = {"horodatage": "2017-07-15T14:30:00", "temperature": 31.5, "humidity": 45.0,
       "wind_speed": 4.9, "general_diffuse_flows": 700.0, "diffuse_flows": 120.0}


def predire(corps, entetes=CLE):
    return client.post("/v1/predict", json=corps, headers=entetes)


# --- les six etapes ---
def test_health():                                       # le service repond, sans cle (sondes)
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["modele_charge"]


def test_prevision_ete():                                # cas nominal : une valeur plausible en kW
    r = predire(ETE)
    assert r.status_code == 200
    assert 10_000 < r.json()["consommation_kw"] < 60_000   # zone 1 en 2017 : 13 900 a 52 200 kW
    assert r.json()["zone"] == "zone1"


def test_temperature_hors_bornes():                      # validation : borne
    assert predire(dict(ETE, temperature=80)).status_code == 422


def test_champ_manquant():                               # validation : champ obligatoire
    assert predire({k: v for k, v in ETE.items() if k != "humidity"}).status_code == 422


def test_champ_inconnu():                                # validation : rien de plus que le contrat
    assert predire(dict(ETE, zone="zone2")).status_code == 422


def test_date_invalide():                                # validation : format de date
    assert predire(dict(ETE, horodatage="hier")).status_code == 422


# --- securite ---
def test_sans_cle():                                     # pratique 2 : cle obligatoire
    assert predire(ETE, entetes={}).status_code == 401


def test_mauvaise_cle():
    assert predire(ETE, entetes={"X-API-Key": "admin"}).status_code == 401


def test_limite_de_debit():                              # pratique 5 : 429 au-dela de la limite
    main.LIMITE, main.appels = 3, main.defaultdict(main.deque)
    codes = [predire(ETE).status_code for _ in range(5)]
    main.LIMITE = 1000
    assert codes == [200, 200, 200, 429, 429]


def test_erreur_discrete():                              # pratique 6 : pas de trace renvoyee au client
    garde, main.modele = main.modele, None               # on casse volontairement le modele
    r = TestClient(main.app, raise_server_exceptions=False).post("/v1/predict", json=ETE, headers=CLE)
    main.modele = garde
    assert r.status_code == 500
    assert "Traceback" not in r.text and "predict" not in r.text
    assert r.json()["detail"] == "erreur interne"
