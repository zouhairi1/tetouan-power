"""Preparation des donnees Tetouan : nettoyage, variables temporelles, decoupage chronologique.

Entree  : data/raw/tetouan_power.csv
Sorties : data/prepared/train.csv (janvier-mai), test.csv (juin), prod.csv (juillet-aout)
Lancer depuis le dossier tetouan-power : python src/prepare.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

RAW = Path("data/raw/tetouan_power.csv")
OUT = Path("data/prepared")

# noms d'origine (avec doubles espaces) -> noms courts et sans espace
COLONNES = {
    "DateTime": "datetime",
    "Temperature": "temperature",
    "Humidity": "humidity",
    "Wind Speed": "wind_speed",
    "general diffuse flows": "general_diffuse_flows",
    "diffuse flows": "diffuse_flows",
    "Zone 1 Power Consumption": "zone1",
    "Zone 2  Power Consumption": "zone2",
    "Zone 3  Power Consumption": "zone3",
}
# variables connues au moment de la prevision : meteo + calendrier (pas le mois :
# le modele ne doit pas apprendre "juillet" qu'il n'a jamais vu)
FEATURES = ["temperature", "humidity", "wind_speed", "general_diffuse_flows", "diffuse_flows",
            "hour", "hour_sin", "hour_cos", "dayofweek", "is_weekend"]


def charger(chemin):
    df = pd.read_csv(chemin)
    df.columns = [" ".join(c.split()) for c in df.columns]      # espaces multiples -> un seul
    df = df.rename(columns={" ".join(k.split()): v for k, v in COLONNES.items()})
    df["datetime"] = pd.to_datetime(df["datetime"], format="%m/%d/%Y %H:%M")
    return df


def nettoyer(df):
    n0 = len(df)
    df = df.drop_duplicates(subset="datetime").sort_values("datetime").reset_index(drop=True)
    df = df.dropna()
    print(f"nettoyage        : {n0} lignes -> {len(df)} (doublons et valeurs manquantes retires)")
    return df


def ajouter_temps(df):
    heure = df["datetime"].dt.hour + df["datetime"].dt.minute / 60   # 13:30 -> 13.5
    df["hour"] = heure
    df["hour_sin"] = np.sin(2 * np.pi * heure / 24)                  # 23 h et 0 h sont voisines
    df["hour_cos"] = np.cos(2 * np.pi * heure / 24)
    df["dayofweek"] = df["datetime"].dt.dayofweek                    # 0 = lundi
    df["is_weekend"] = (df["dayofweek"] >= 5).astype(int)
    return df


def decouper(df, p):
    t = df["datetime"]
    return {
        "train": df[t < p["train_end"]],
        "test": df[(t >= p["train_end"]) & (t < p["test_end"])],
        "prod": df[(t >= p["test_end"]) & (t < p["prod_end"])],
    }


def main():
    p = yaml.safe_load(open("params.yaml"))["prepare"]
    df = ajouter_temps(nettoyer(charger(RAW)))
    OUT.mkdir(parents=True, exist_ok=True)
    garder = ["datetime"] + FEATURES + [p["target"]]
    for nom, part in decouper(df, p).items():
        part[garder].to_csv(OUT / f"{nom}.csv", index=False)
        print(f"{nom:5s} : {len(part):6d} lignes, du {part['datetime'].min():%Y-%m-%d} "
              f"au {part['datetime'].max():%Y-%m-%d}, temperature moyenne "
              f"{part['temperature'].mean():5.1f} C, {p['target']} moyenne {part[p['target']].mean():8.0f}")
    print(f"variables        : {FEATURES}")
    print(f"cible            : {p['target']}")


if __name__ == "__main__":
    main()
