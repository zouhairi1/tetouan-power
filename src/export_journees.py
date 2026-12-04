"""Exporte les journees rejouees par le site web et l'application mobile.

Entree : data/prepared/prod.csv (production simulee, jamais vue a l'entrainement)
Sortie : models/journees.csv (meteo et consommation reelle, pas de 10 minutes)
L'API lit ce fichier : elle ne depend donc pas du dossier data/, absent de l'image Docker.
Lancer depuis le dossier tetouan-power : python src/export_journees.py
"""
import pandas as pd

COLONNES = ["datetime", "temperature", "humidity", "wind_speed", "general_diffuse_flows",
            "diffuse_flows", "zone1"]

df = pd.read_csv("data/prepared/prod.csv")[COLONNES]
df["zone1"] = df["zone1"].round(1)
df.to_csv("models/journees.csv", index=False)
print(f"exporte : {len(df)} mesures, du {df['datetime'].min()} au {df['datetime'].max()} -> models/journees.csv")
