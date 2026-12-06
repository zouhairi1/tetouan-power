"""API REST de prevision de la consommation electrique (trois zones de Tetouan et total de la ville).

Construite en six etapes (TP 10) : (1) modele charge une seule fois, (2) schema d'entree avec
types et bornes, champs inconnus refuses, (3) schema de sortie fixe, (4) routes versionnees /v2,
(5) journal sans donnees sensibles, (6) tests dans tests/test_api.py.
Securisee selon les 8 pratiques du TP 10 : HTTPS (au lancement), cle d'API, secret lu dans
l'environnement, validation, limite de debit, erreurs discretes, conteneur non root (Dockerfile),
journal sans donnees sensibles.
La version 1 demandait la meteo. La version 2 prevoit a partir de la consommation des 7 derniers jours.
La version 3 connait le calendrier marocain, et prevoit encore si les mesures d'hier manquent (modele de secours).
Lancer depuis le dossier tetouan-power :
  uvicorn api.main:app --port 8443 --env-file .env --ssl-certfile certs/server.pem --ssl-keyfile certs/server.key
"""
import json
import logging
import os
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import date, datetime, timedelta
from typing import Literal

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from api import mesures
from api.prevision import HistoriqueInsuffisant, calculer

INFO = json.load(open("models/model_info.json"))
VERSION_MODELE = str(INFO["version"])
CLE_API = os.environ["API_KEY"]                          # pratiques 2 et 3 : secret lu dans l'environnement
LIMITE = int(os.getenv("LIMITE_PAR_MINUTE", "60"))       # pratique 5 : requetes par minute et par cle
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
journal = logging.getLogger("tetouan-api")
modele = joblib.load("models/model.pkl")                 # (1) charge une seule fois, au demarrage
secours = joblib.load("models/secours.pkl")              # si les mesures d'hier manquent : prevision depuis avant-hier
modele.n_jobs = secours.n_jobs = 1   # une requete = 1 coeur ; le parallelisme vient des processus (--workers)
mesures.initialiser()
app = FastAPI(title="API Tetouan Power - prevision de consommation", version=VERSION_MODELE)

# CORS (TP 11) : seules les pages web de ORIGINES_WEB (.env, separees par des virgules) peuvent appeler l'API
ORIGINES = [o.strip() for o in os.getenv("ORIGINES_WEB", "").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ORIGINES, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type", "X-API-Key"])
journal.info("origines web autorisees (CORS) : %s", ORIGINES or "AUCUNE")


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


# --- (2) ce que l'API accepte, (3) ce qu'elle renvoie ---
Zone = Literal["ville", "zone1", "zone2", "zone3"]


class Demande(BaseModel):
    model_config = ConfigDict(extra="forbid")            # champ inconnu = requete refusee
    zone: Zone = Field("ville", description="une zone, ou le total de la ville")
    jour: date | None = Field(None, description="journee a prevoir ; par defaut, la journee en cours")
    maintenant: str | None = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
                                   description="heure actuelle : la suite de la journee est corrigee avec les mesures recues")
    ecart_hier: float = Field(0, ge=-30, le=30, description="scenario : % ajoute a la consommation de la veille")
    jour_ferie: bool = Field(False, description="scenario : la journee est feriee (les vrais feries sont deja connus)")


class Point(BaseModel):
    heure: str
    prevision_kw: float                                  # faite a minuit
    actuelle_kw: float                                   # corrigee avec les mesures de la journee
    marge_kw: float                                      # 90 % des erreurs de juillet 2017 etaient plus petites
    reel_kw: float | None                                # None : pas encore mesure


class Pic(BaseModel):
    zone: Zone
    pic_kw: float
    pic_heure: str


class Journee(BaseModel):
    zone: Zone
    jour: date
    jour_courant: date                                   # la journee en cours, ou celle que l'on rejoue
    rejeu: bool                                          # True : les mesures ne vont pas jusqu'a aujourd'hui
    secours: bool                                        # True : mesures d'hier absentes, prevision depuis avant-hier
    premier_jour: date
    dernier_jour: date
    points: list[Point]
    pics: list[Pic]
    version_modele: str
    id_requete: str


class Mesure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horodatage: datetime
    zone1: float = Field(gt=0, le=1_000_000, description="kW")
    zone2: float = Field(gt=0, le=1_000_000, description="kW")
    zone3: float = Field(gt=0, le=1_000_000, description="kW")


class Envoi(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mesures: list[Mesure] = Field(min_length=1, max_length=5000)


class Recu(BaseModel):
    enregistrees: int
    premier_jour: date
    dernier_jour: date


# --- (4) routes ---
@app.get("/health")                                      # le service est-il pret ? (sans cle : sondes Kubernetes)
def health():
    return {"statut": "ok", "modele_charge": modele is not None}


@app.get("/v2/modele", dependencies=[Depends(limiter_debit)])
def infos_modele():
    return {"nom": INFO["nom"], "version_modele": VERSION_MODELE, "type": INFO["type"],
            "erreur_moyenne_kw": INFO["test_mae"], "erreur_moyenne_pourcent": INFO["test_mape"]}


def jour_courant(premier, dernier):
    """Aujourd'hui si les mesures sont a jour. Sinon on rejoue le meme jour du dernier mois mesure."""
    aujourdhui = date.today()
    if premier <= aujourdhui <= dernier + timedelta(1):    # +1 jour : le modele de secours (hier pas encore recu)
        return aujourdhui, False
    fin = dernier - timedelta(1)                         # derniere journee entierement mesuree
    candidats = [fin - timedelta(k) for k in range(31)]
    return next((j for j in candidats if j.day == aujourdhui.day and j >= premier), fin), True


@app.post("/v2/journee", response_model=Journee, dependencies=[Depends(limiter_debit)])
def journee(d: Demande):
    debut = time.perf_counter()
    premier, dernier = mesures.jours_previsibles()
    if premier > dernier:
        raise HTTPException(status_code=409, detail="il faut 7 jours de mesures sans interruption")
    courant, rejeu = jour_courant(premier, dernier)
    jour = d.jour or courant
    if not premier <= jour <= dernier + timedelta(1):
        raise HTTPException(status_code=404, detail="aucune prevision possible pour cette journee")
    connues = 0 if d.maintenant is None else int(d.maintenant[:2]) * 6 + int(d.maintenant[3:]) // 10
    try:
        tables, mode = calculer({"normal": modele, "secours": secours}, INFO, mesures.lire(jour), d.ecart_hier,
                                d.jour_ferie, connues)
    except HistoriqueInsuffisant:
        raise HTTPException(status_code=409, detail="il manque des mesures dans les jours precedents") from None
    heures = [f"{i // 6:02d}:{i % 6}0" for i in range(144)]
    points = [Point(heure=h, prevision_kw=round(l.prevision, 1), actuelle_kw=round(l.actuelle, 1),
                    marge_kw=round(l.marge, 1), reel_kw=None if pd.isna(l.reel) else round(l.reel, 1))
              for h, l in zip(heures, tables[d.zone].itertuples())]
    pics = [Pic(zone=z, pic_kw=round(t["actuelle"].max(), 1), pic_heure=heures[int(t["actuelle"].argmax())])
            for z, t in tables.items()]
    rid = uuid.uuid4().hex[:8]
    journal.info("journee id=%s version=%s zone=%s mode=%s duree_ms=%.1f",
                 rid, VERSION_MODELE, d.zone, mode, (time.perf_counter() - debut) * 1000)     # (5) aucune consommation au journal
    return Journee(zone=d.zone, jour=jour, jour_courant=courant, rejeu=rejeu, secours=mode == "secours",
                   premier_jour=premier, dernier_jour=dernier,
                   points=points, pics=pics, version_modele=VERSION_MODELE, id_requete=rid)


@app.post("/v2/mesures", response_model=Recu, dependencies=[Depends(limiter_debit)])
def recevoir(envoi: Envoi):
    df = pd.DataFrame([m.model_dump() for m in envoi.mesures]).rename(columns={"horodatage": "datetime"})
    df["datetime"] = [h.replace(tzinfo=None) for h in df["datetime"]]    # heure locale du reseau
    mesures.ajouter(df)
    premier, dernier = mesures.jours_previsibles()
    journal.info("mesures recues : %d", len(df))
    return Recu(enregistrees=len(df), premier_jour=premier, dernier_jour=dernier)
