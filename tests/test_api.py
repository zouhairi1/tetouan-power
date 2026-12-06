"""Tests automatiques de l'API (TP 10) : TestClient demarre l'application en memoire, sans serveur.
Lancer depuis le dossier tetouan-power : python -m pytest -q
"""
import os
import tempfile
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ["API_KEY"] = "cle-de-test"                    # cle factice, jamais la vraie (.env)
os.environ["LIMITE_PAR_MINUTE"] = "1000"
os.environ["BASE_MESURES"] = str(Path(tempfile.mkdtemp()) / "mesures.db")     # jamais la vraie base

import pandas as pd                                      # noqa: E402
import pytest                                            # noqa: E402
from fastapi.testclient import TestClient                # noqa: E402

import api.main as main                                  # noqa: E402
from api import mesures                                  # noqa: E402

client = TestClient(main.app)
CLE = {"X-API-Key": "cle-de-test"}


def journee(entetes=CLE, **corps):
    return client.post("/v2/journee", json={"jour": "2017-08-24", **corps}, headers=entetes)


@pytest.fixture
def base_vide(tmp_path, monkeypatch):                    # base neuve avec seulement la demonstration
    monkeypatch.setattr(mesures, "BASE", tmp_path / "mesures.db")
    mesures.initialiser()


# --- les six etapes ---
def test_health():                                       # le service repond, sans cle (sondes)
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["modele_charge"]


def test_journee_complete():                             # 24 h, une valeur toutes les 10 minutes
    r = journee(zone="zone1")
    points = r.json()["points"]
    assert r.status_code == 200 and len(points) == 144
    assert points[0]["heure"] == "00:00" and points[-1]["heure"] == "23:50"
    assert all(10_000 < p["prevision_kw"] < 60_000 for p in points)     # zone 1 en 2017 : 13 900 a 52 200 kW


def test_ville_est_la_somme_des_zones():
    total, *zones = [journee(zone=z).json()["points"][120]["prevision_kw"] for z in ("ville", "zone1", "zone2", "zone3")]
    assert total == pytest.approx(sum(zones), abs=1)


def test_mieux_que_copier_hier():                        # la raison d'etre du modele, sur une semaine jamais vue
    erreur, hier = 0, 0
    for j in range(14, 21):
        p = journee(jour=f"2017-08-{j}", zone="zone1").json()["points"]
        veille = journee(jour=f"2017-08-{j - 1}", zone="zone1").json()["points"]
        erreur += sum(abs(a["reel_kw"] - a["prevision_kw"]) for a in p)
        hier += sum(abs(a["reel_kw"] - b["reel_kw"]) for a, b in zip(p, veille))
    assert erreur < hier


@pytest.mark.parametrize("faux", [{"zone": "zone9"}, {"ecart_hier": 80}, {"jour": "hier"}, {"maintenant": "25:00"}, {"meteo": 20}])
def test_entree_refusee(faux):                           # validation : bornes, formats, champ inconnu
    assert journee(**faux).status_code == 422


@pytest.mark.parametrize("jour", ["2017-07-02", "2030-01-01"])       # pas 7 jours de mesures avant, ou trop loin
def test_journee_impossible(jour):
    assert journee(jour=jour).status_code == 404


# --- securite ---
def test_sans_cle():                                     # pratique 2 : cle obligatoire
    assert journee(entetes={}).status_code == 401
    assert client.post("/v2/mesures", json={"mesures": []}).status_code == 401


def test_mauvaise_cle():
    assert journee(entetes={"X-API-Key": "admin"}).status_code == 401


def test_limite_de_debit():                              # pratique 5 : 429 au-dela de la limite
    main.LIMITE, main.appels = 3, main.defaultdict(main.deque)
    codes = [journee().status_code for _ in range(5)]
    main.LIMITE = 1000
    assert codes == [200, 200, 200, 429, 429]


def test_erreur_discrete():                              # pratique 6 : pas de trace renvoyee au client
    garde, main.modele = main.modele, None               # on casse volontairement le modele
    r = TestClient(main.app, raise_server_exceptions=False).post("/v2/journee", json={}, headers=CLE)
    main.modele = garde
    assert r.status_code == 500
    assert "Traceback" not in r.text and "predict" not in r.text
    assert r.json()["detail"] == "erreur interne"


# --- fonctions pour l'operateur ---
def test_correction_en_cours_de_journee():               # les mesures recues ameliorent la suite, pas le passe
    avec = sans = 0
    for j in range(14, 21):                              # une semaine : un seul jour ne prouve rien
        p = journee(jour=f"2017-08-{j}", zone="zone1", maintenant="14:00").json()["points"]
        assert all(x["actuelle_kw"] == x["prevision_kw"] for x in p[:84])
        avec += sum(abs(x["actuelle_kw"] - x["reel_kw"]) for x in p[84:90])
        sans += sum(abs(x["prevision_kw"] - x["reel_kw"]) for x in p[84:90])
    assert avec < sans


def test_scenario_plus_haut():                           # une veille plus forte donne une prevision plus forte
    normal, fort = (max(p["prevision_kw"] for p in journee(ecart_hier=e).json()["points"]) for e in (0, 10))
    assert fort > normal


def test_demonstration_rejouee(base_vide):               # sans mesures recentes, on rejoue le dernier mois connu
    r = client.post("/v2/journee", json={}, headers=CLE).json()
    assert r["rejeu"] and r["jour"].startswith("2017-")


def test_client_envoie_ses_mesures(base_vide):           # ses propres donnees, horaires, d'une autre taille, jusqu'a hier
    hier = datetime.combine(date.today(), datetime.min.time())
    demo = pd.read_csv(mesures.DEMO).iloc[:10 * 144:6]
    envoi = [{"horodatage": (hier - timedelta(days=10) + timedelta(hours=i)).isoformat(),
              **{z: round(v / 10, 1) for z, v in l.items()}} for i, l in enumerate(demo[["zone1", "zone2", "zone3"]].to_dict("records"))]
    r = client.post("/v2/mesures", json={"mesures": envoi}, headers=CLE)
    assert r.status_code == 200 and r.json()["enregistrees"] == 240
    j = client.post("/v2/journee", json={"zone": "zone1"}, headers=CLE).json()
    assert not j["rejeu"] and j["jour"] == date.today().isoformat()
    assert j["points"][0]["reel_kw"] is None             # la journee n'est pas encore mesuree
    assert 1_000 < max(p["prevision_kw"] for p in j["points"]) < 6_000


def test_hier_manquant(base_vide):                       # les mesures d'hier ne sont pas arrivees : modele de secours
    with closing(mesures.connexion()) as c, c:
        c.execute("DELETE FROM mesures WHERE date(datetime) = '2017-08-23'")
    j = journee(zone="zone1").json()
    assert j["secours"] and len(j["points"]) == 144
    assert all(10_000 < p["prevision_kw"] < 60_000 for p in j["points"])
    assert not journee(jour="2017-08-22").json()["secours"]                   # journee normale avant le trou
    assert journee(jour="2017-08-25").status_code == 409                      # le trou est au milieu des 7 jours


def test_calendrier_connu():                             # le 14 aout 2017 est ferie : le modele le sait sans qu'on le dise
    ferie = max(p["prevision_kw"] for p in journee(jour="2017-08-14").json()["points"])
    dit = max(p["prevision_kw"] for p in journee(jour="2017-08-14", jour_ferie=True).json()["points"])
    assert ferie == dit


def test_mesure_negative_refusee():
    m = {"horodatage": "2026-01-01T00:00:00", "zone1": -5, "zone2": 10, "zone3": 10}
    assert client.post("/v2/mesures", json={"mesures": [m]}, headers=CLE).status_code == 422
