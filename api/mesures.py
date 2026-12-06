"""Mesures de consommation recues par l'API, gardees dans une base SQLite.

Au premier demarrage, la base recoit les mesures de demonstration (juillet-aout 2017).
Un client envoie ensuite les siennes avec POST /v2/mesures.
"""
import os
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from src.variables import JOURS_REQUIS, PAR_JOUR, ZONES

JOURS_LUS = JOURS_REQUIS + 1                             # un jour de plus : le modele de secours part d'avant-hier

BASE = Path(os.getenv("BASE_MESURES", "donnees/mesures.db"))
DEMO = "models/mesures_demo.csv"
TROU_MAX = 5                                             # trous de moins d'une heure : completes (mesures horaires acceptees)


def connexion():
    BASE.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(BASE, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS mesures (datetime TEXT PRIMARY KEY, zone1 REAL, zone2 REAL, zone3 REAL)")
    return c


def ajouter(df):
    """Ajoute ou remplace des mesures. Une meme heure envoyee deux fois n'est gardee qu'une fois."""
    heures = pd.to_datetime(df["datetime"]).dt.floor("10min").dt.strftime("%Y-%m-%d %H:%M:%S")
    with closing(connexion()) as c, c:
        c.executemany("INSERT OR REPLACE INTO mesures VALUES (?, ?, ?, ?)", zip(heures, *(df[z].astype(float) for z in ZONES)))


def initialiser():
    with closing(connexion()) as c:
        vide = c.execute("SELECT NOT EXISTS (SELECT 1 FROM mesures)").fetchone()[0]
    if vide:
        ajouter(pd.read_csv(DEMO))


def jours_previsibles():
    """(premier, dernier) jour que l'on peut prevoir, d'apres la derniere periode de mesures sans interruption."""
    with closing(connexion()) as c:
        jours = [date.fromisoformat(j) for (j,) in c.execute("SELECT DISTINCT date(datetime) FROM mesures ORDER BY 1 DESC")]
        derniere = c.execute("SELECT max(datetime) FROM mesures").fetchone()[0]
    premier = jours[0]
    for j in jours[1:]:
        if premier - j > timedelta(2):                   # un jour manquant n'interrompt pas (modele de secours)
            break
        premier = j
    complet = derniere[11:13] == "23"                    # journee terminee : on peut prevoir le lendemain
    return premier + timedelta(JOURS_REQUIS), jours[0] + timedelta(1 if complet else 0)


def lire(jour):
    """Les 8 jours avant la journee, puis la journee elle-meme (vide si elle n'est pas encore mesuree)."""
    grille = pd.date_range(jour - timedelta(JOURS_LUS), periods=(JOURS_LUS + 1) * PAR_JOUR, freq="10min")
    with closing(connexion()) as c:
        df = pd.read_sql_query("SELECT * FROM mesures WHERE datetime BETWEEN ? AND ?", c, parse_dates=["datetime"],
                               params=(str(grille[0]), str(grille[-1])))
    df = df.set_index("datetime").reindex(grille).astype(float)
    df = df.interpolate(limit=TROU_MAX, limit_area="inside")
    passe = JOURS_LUS * PAR_JOUR
    df.iloc[:passe] = df.iloc[:passe].ffill(limit=TROU_MAX)
    return df.rename_axis("datetime").reset_index()
