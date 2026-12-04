"""API REST de prevision de la consommation electrique (zone 1 de Tetouan).

Construite en six etapes (TP 10) : (1) modele charge une seule fois, (2) schema d'entree avec
types et bornes, champs inconnus refuses, (3) schema de sortie fixe, (4) routes versionnees /v1,
(5) journal sans donnees sensibles, (6) tests dans tests/test_api.py.
Securisee selon les 8 pratiques du TP 10 : HTTPS (au lancement), cle d'API, secret lu dans
l'environnement, validation, limite de debit, erreurs discretes, conteneur non root (Dockerfile),
journal sans donnees sensibles.
Lancer depuis le dossier tetouan-power :
  uvicorn api.main:app --port 8443 --env-file .env --ssl-certfile certs/server.pem --ssl-keyfile certs/server.key
"""
import json
import logging
import math
import os
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import date, datetime

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

INFO = json.load(open("models/model_info.json"))
VERSION_MODELE = str(INFO["version"])
CLE_API = os.environ["API_KEY"]                          # pratiques 2 et 3 : secret lu dans l'environnement
LIMITE = int(os.getenv("LIMITE_PAR_MINUTE", "60"))       # pratique 5 : requetes par minute et par cle
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
journal = logging.getLogger("tetouan-api")
modele = joblib.load("models/model.pkl")                 # (1) charge une seule fois, au demarrage
modele.n_jobs = 1   # une requete = 1 coeur ; le parallelisme vient des processus (--workers), pas de chaque requete
app = FastAPI(title="API Tetouan Power - prevision de consommation (zone 1)", version=VERSION_MODELE)


# CORS (TP 11) : seules les pages web de ORIGINES_WEB (.env, separees par des virgules) peuvent appeler l'API
ORIGINES = [o.strip() for o in os.getenv("ORIGINES_WEB", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINES, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type", "X-API-Key"])
journal.info("origines web autorisees (CORS) : %s", ORIGINES or "AUCUNE")

JOURNEES = pd.read_csv("models/journees.csv", parse_dates=["datetime"])   # journees rejouees (src/export_journees.py)


@app.exception_handler(Exception)                        # pratique 6 : erreurs discretes
async def erreur_interne(request: Request, exc: Exception):
    rid = uuid.uuid4().hex[:8]
    journal.error("erreur id=%s %s", rid, type(exc).__name__)   # le detail reste dans le journal du serveur
    return JSONResponse(status_code=500, content={"detail": "erreur interne", "id_requete": rid})


schema_cle = APIKeyHeader(name="X-API-Key", auto_error=False)    # cle dans l'en-tete X-API-Key


def verifier_cle(cle: str | None = Security(schema_cle)):
    if not cle or not secrets.compare_digest(cle, CLE_API):      # comparaison a temps constant
        raise HTTPException(status_code=401, detail="cle d'API absente ou invalide")
    return cle


appels = defaultdict(deque)                              # heures des derniers appels, par cle


def limiter_debit(cle: str = Depends(verifier_cle)):
    maintenant, fenetre = time.time(), appels[cle]
    while fenetre and maintenant - fenetre[0] > 60:      # on oublie les appels de plus d'une minute
        fenetre.popleft()
    if len(fenetre) >= LIMITE:
        raise HTTPException(status_code=429, detail="trop de requetes, reessayez dans une minute")
    fenetre.append(maintenant)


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


@app.get("/health")                                      # (4) le service est-il pret ? (sans cle : sondes Kubernetes)
def health():
    return {"statut": "ok", "modele_charge": modele is not None}


@app.get("/v1/model-info", dependencies=[Depends(limiter_debit)])
def model_info():
    return {"nom": INFO["nom"], "version_modele": VERSION_MODELE, "type": INFO["type"],
            "variables_entree": list(Mesure.model_fields), "mae_test_kw": INFO["test_mae"]}


@app.post("/v1/predict", response_model=Prevision, dependencies=[Depends(limiter_debit)])
def predict(m: Mesure):
    debut = time.perf_counter()
    kw = float(modele.predict(variables(m))[0])
    rid = uuid.uuid4().hex[:8]
    duree = (time.perf_counter() - debut) * 1000
    journal.info("prevision id=%s version=%s kw=%.0f duree_ms=%.1f",
                 rid, VERSION_MODELE, kw, duree)         # (5) aucune donnee d'entree au journal
    return Prevision(consommation_kw=round(kw, 1), zone="zone1", version_modele=VERSION_MODELE,
                     id_requete=rid)


# --- journee complete, pour le site web et l'application mobile (TP 11) ---
class DemandeJournee(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jour: date = Field(description="journee a prevoir, ex. 2017-08-24")
    ecart_temperature: float = Field(0, ge=-15, le=15, description="degres ajoutes a la meteo du jour")
    ecart_humidite: float = Field(0, ge=-40, le=40, description="points d'humidite ajoutes")
    ecart_vent: float = Field(0, ge=-5, le=10, description="m/s ajoutes au vent")


class Point(BaseModel):
    heure: str
    prevision_kw: float
    reel_kw: float
    temperature: float
    humidite: float
    vent: float
    rayonnement: float
    rayonnement_diffus: float


class Journee(BaseModel):
    jour: date
    premier_jour: date
    dernier_jour: date
    marge_kw: float                                      # erreur moyenne du modele sur la periode de test
    points: list[Point]
    version_modele: str
    id_requete: str


@app.post("/v1/journee", response_model=Journee, dependencies=[Depends(limiter_debit)])
def journee(d: DemandeJournee):
    debut = time.perf_counter()
    jours = JOURNEES["datetime"].dt.date
    j = JOURNEES[jours == d.jour].reset_index(drop=True)
    if j.empty:
        raise HTTPException(status_code=404, detail="aucune donnee pour cette journee")
    j["temperature"] += d.ecart_temperature
    j["humidity"] = (j["humidity"] + d.ecart_humidite).clip(0, 100)
    j["wind_speed"] = (j["wind_speed"] + d.ecart_vent).clip(0, 30)
    X = pd.concat([variables(Mesure(horodatage=l.datetime, temperature=l.temperature, humidity=l.humidity,
                                    wind_speed=l.wind_speed, general_diffuse_flows=l.general_diffuse_flows,
                                    diffuse_flows=l.diffuse_flows)) for l in j.itertuples()])
    kw = modele.predict(X)                               # une seule prediction pour les 144 mesures
    rid = uuid.uuid4().hex[:8]
    journal.info("journee id=%s version=%s pic_kw=%.0f duree_ms=%.1f",
                 rid, VERSION_MODELE, kw.max(), (time.perf_counter() - debut) * 1000)
    points = [Point(heure=f"{l.datetime:%H:%M}", prevision_kw=round(float(p), 1), reel_kw=l.zone1,
                    temperature=round(l.temperature, 1), humidite=round(l.humidity, 1),
                    vent=round(l.wind_speed, 1), rayonnement=l.general_diffuse_flows,
                    rayonnement_diffus=l.diffuse_flows)
              for l, p in zip(j.itertuples(), kw)]
    return Journee(jour=d.jour, premier_jour=jours.min(), dernier_jour=jours.max(),
                   marge_kw=float(INFO["test_mae"]), points=points, version_modele=VERSION_MODELE, id_requete=rid)
