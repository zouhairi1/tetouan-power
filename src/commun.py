"""Module commun de la partie 3 : donnees preparees, variables, metriques, connexion MLflow."""
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

DOSSIER = Path("data/prepared")
FEATURES = ["temperature", "humidity", "wind_speed", "general_diffuse_flows", "diffuse_flows",
            "hour", "hour_sin", "hour_cos", "dayofweek", "is_weekend"]
CIBLE = yaml.safe_load(open("params.yaml"))["prepare"]["target"]
EXPERIENCE = "tetouan-power"


def charger(partie):
    """Renvoie (df, X, y) pour 'train', 'test' ou 'prod'."""
    df = pd.read_csv(DOSSIER / f"{partie}.csv", parse_dates=["datetime"])
    return df, df[FEATURES], df[CIBLE]


def metriques(y, pred, prefixe):
    """MAE et RMSE en kW, R2, MAPE en %."""
    return {
        f"{prefixe}_mae": round(float(mean_absolute_error(y, pred)), 1),
        f"{prefixe}_rmse": round(float(np.sqrt(mean_squared_error(y, pred))), 1),
        f"{prefixe}_r2": round(float(r2_score(y, pred)), 4),
        f"{prefixe}_mape": round(float(np.mean(np.abs((y - pred) / y)) * 100), 2),
    }


def connecter_mlflow():
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment(EXPERIENCE)


def graphique_semaine(df, pred, titre, chemin):
    """Courbe reelle vs prevue sur les 7 premiers jours de la periode."""
    debut = df["datetime"].min()
    m = df["datetime"] < debut + pd.Timedelta(days=7)
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(df.loc[m, "datetime"], df.loc[m, CIBLE], label="reel", lw=1.2)
    ax.plot(df.loc[m, "datetime"], np.asarray(pred)[m.to_numpy()], label="prevu", lw=1.2)
    ax.set_title(titre); ax.set_ylabel(f"{CIBLE} (kW)"); ax.legend()
    fig.tight_layout(); fig.savefig(chemin, dpi=110); plt.close(fig)
