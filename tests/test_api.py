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


# --- journee complete (TP 11) ---
def journee(**corps):
    return client.post("/v1/journee", json=corps, headers=CLE)


def test_journee_complete():                             # 24 h, une mesure toutes les 10 minutes
    r = journee(jour="2017-08-24")
    points = r.json()["points"]
    assert r.status_code == 200 and len(points) == 144
    assert points[0]["heure"] == "00:00" and points[-1]["heure"] == "23:50"


def test_journee_identique_a_predict():                  # meme meteo, meme heure -> meme prevision que /v1/predict
    l = main.JOURNEES[main.JOURNEES["datetime"] == "2017-08-24 20:00"].iloc[0]
    seule = predire({"horodatage": l.datetime.isoformat(), **{c: float(l[c]) for c in list(ETE)[1:]}}).json()
    point = next(p for p in journee(jour="2017-08-24").json()["points"] if p["heure"] == "20:00")
    assert point["prevision_kw"] == seule["consommation_kw"]


def test_journee_scenario():                             # changer la meteo change la courbe
    normal, froid = journee(jour="2017-08-24").json(), journee(jour="2017-08-24", ecart_temperature=-8).json()
    assert normal["points"] != froid["points"]


def test_journee_inconnue():
    assert journee(jour="2030-01-01").status_code == 404


def test_journee_ecart_hors_bornes():
    assert journee(jour="2017-08-24", ecart_temperature=60).status_code == 422


def test_journee_sans_cle():
    assert client.post("/v1/journee", json={"jour": "2017-08-24"}).status_code == 401
