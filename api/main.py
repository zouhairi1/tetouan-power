"""API REST de prevision de la consommation electrique (zone 1 de Tetouan).

Construite en six etapes (TP 10) : (1) modele charge une seule fois, (2) schema d'entree avec
types et bornes, champs inconnus refuses, (3) schema de sortie fixe, (4) routes versionnees /v1,
(5) journal sans donnees sensibles, (6) tests dans tests/test_api.py.
Lancer depuis le dossier tetouan-power : uvicorn api.main:app --port 8000
"""
import json
import logging
import math
import time
import uuid
from datetime import datetime

import joblib
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

INFO = json.load(open("models/model_info.json"))
VERSION_MODELE = str(INFO["version"])
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
journal = logging.getLogger("tetouan-api")
modele = joblib.load("models/model.pkl")                 # (1) charge une seule fois, au demarrage
modele.n_jobs = 1   # une requete = 1 coeur ; le parallelisme vient des processus (--workers), pas de chaque requete
app = FastAPI(title="API Tetouan Power - prevision de consommation (zone 1)", version=VERSION_MODELE)


class Mesure(BaseModel):                                 # (2) ce que l'API accepte
    model_config = ConfigDict(extra="forbid")            # champ inconnu = requete refusee
    horodatage: datetime = Field(description="date et heure de la prevision, ex. 2017-07-15T14:30:00")
    temperature: float = Field(ge=-10, le=50, description="temperature en degres C")
    humidity: float = Field(ge=0, le=100, description="humidite en %")
    wind_speed: float = Field(ge=0, le=30, description="vitesse du vent en m/s")
    general_diffuse_flows: float = Field(ge=0, le=1500, description="rayonnement general diffus")
    diffuse_flows: float = Field(ge=0, le=1500, description="rayonnement diffus")


class Prevision(BaseModel):                              # (3) ce que l'API renvoie, toujours pareil
    consommation_kw: float
    zone: str
    version_modele: str
    id_requete: str


def variables(m: Mesure) -> pd.DataFrame:
    """Calcule les variables temporelles comme src/prepare.py : le client n'a pas a les connaitre."""
    heure = m.horodatage.hour + m.horodatage.minute / 60
    ligne = {"temperature": m.temperature, "humidity": m.humidity, "wind_speed": m.wind_speed,
             "general_diffuse_flows": m.general_diffuse_flows, "diffuse_flows": m.diffuse_flows,
             "hour": heure, "hour_sin": math.sin(2 * math.pi * heure / 24),
             "hour_cos": math.cos(2 * math.pi * heure / 24),
             "dayofweek": m.horodatage.weekday(), "is_weekend": int(m.horodatage.weekday() >= 5)}
    return pd.DataFrame([ligne])[INFO["variables"]]


@app.get("/health")                                      # (4) le service est-il pret ?
def health():
    return {"statut": "ok", "modele_charge": modele is not None}


@app.get("/v1/model-info")
def model_info():
    return {"nom": INFO["nom"], "version_modele": VERSION_MODELE, "type": INFO["type"],
            "variables_entree": list(Mesure.model_fields), "mae_test_kw": INFO["test_mae"]}


@app.post("/v1/predict", response_model=Prevision)
def predict(m: Mesure):
    debut = time.perf_counter()
    kw = float(modele.predict(variables(m))[0])
    rid = uuid.uuid4().hex[:8]
    duree = (time.perf_counter() - debut) * 1000
    journal.info("prevision id=%s version=%s kw=%.0f duree_ms=%.1f",
                 rid, VERSION_MODELE, kw, duree)         # (5) aucune donnee d'entree au journal
    return Prevision(consommation_kw=round(kw, 1), zone="zone1", version_modele=VERSION_MODELE,
                     id_requete=rid)
