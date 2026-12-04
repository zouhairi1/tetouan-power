"""Preparation des donnees Tetouan : nettoyage, variables, decoupage chronologique.

Entree  : data/raw/tetouan_power.csv
Sorties : data/prepared/train.csv, test.csv, prod.csv (dates dans params.yaml), une ligne par instant et par zone
Lancer depuis le dossier tetouan-power : python src/prepare.py
"""
from pathlib import Path

import pandas as pd
import yaml

from variables import FEATURES, ajouter_temps, construire  # noqa: F401  (ajouter_temps sert aussi a comparer.py)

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


def decouper(df, p):
    t = df["datetime"]
    return {
        "train": df[t < p["train_end"]],
        "test": df[(t >= p["train_end"]) & (t < p["test_end"])],
        "prod": df[(t >= p["test_end"]) & (t < p["prod_end"])],
    }


def main():
    p = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]
    df = construire(nettoyer(charger(RAW))).dropna()             # la premiere semaine n'a pas de passe : retiree
    df["ecart"] = (df["conso"] - df["hier"]) / df["niveau"]      # ce que le modele apprend
    OUT.mkdir(parents=True, exist_ok=True)
    for nom, part in decouper(df, p).items():
        part[["datetime"] + FEATURES + ["hier", "niveau", "conso", "ecart"]].to_csv(OUT / f"{nom}.csv", index=False)
        print(f"{nom:5s} : {len(part):6d} lignes, du {part['datetime'].min():%Y-%m-%d} au {part['datetime'].max():%Y-%m-%d}, "
              f"consommation moyenne {part.groupby('zone')['conso'].mean().round(0).astype(int).to_dict()} kW")
    print(f"variables        : {FEATURES}")


if __name__ == "__main__":
    main()
