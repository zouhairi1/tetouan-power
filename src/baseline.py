"""Modele de reference : consommation moyenne de l'entrainement pour chaque heure de la journee.

Tout modele plus complexe doit faire mieux que lui, sinon il ne sert a rien.
Evalue sur juin (test) et sur juillet-aout (production simulee), journalise dans MLflow.
Lancer depuis le dossier tetouan-power : python src/baseline.py
"""
import json
from pathlib import Path

import mlflow
import yaml

from commun import CIBLE, charger, connecter_mlflow, graphique_semaine, metriques

Path("reports").mkdir(exist_ok=True)
train, _, y_train = charger("train")
moyenne_heure = y_train.groupby(train["hour"].astype(int)).mean()      # 24 valeurs, une par heure


def predire(df):
    return df["hour"].astype(int).map(moyenne_heure).to_numpy()


connecter_mlflow()
with mlflow.start_run(run_name="baseline-moyenne-par-heure"):
    fenetre = yaml.safe_load(open("params.yaml"))["prepare"]
    mlflow.log_params({"modele": "moyenne par heure", "cible": CIBLE,
                       "train_end": fenetre["train_end"], "test_end": fenetre["test_end"]})
    mets = {}
    for partie in ["test", "prod"]:
        df, _, y = charger(partie)
        pred = predire(df)
        mets.update(metriques(y, pred, partie))
        graphique_semaine(df, pred, f"Baseline - premiere semaine ({partie})",
                          f"reports/baseline_{partie}.png")
        mlflow.log_artifact(f"reports/baseline_{partie}.png")
    mlflow.log_metrics(mets)
    json.dump(mets, open("reports/metrics_baseline.json", "w"), indent=2)
    print("moyenne par heure (kW) :", moyenne_heure.round(0).astype(int).to_dict())
    for partie in ["test", "prod"]:
        print(f"{partie:5s} : MAE {mets[partie + '_mae']:7.1f} kW | RMSE {mets[partie + '_rmse']:7.1f} kW | "
              f"R2 {mets[partie + '_r2']:.4f} | MAPE {mets[partie + '_mape']:5.2f} %")
    print("run MLflow :", mlflow.active_run().info.run_id)
