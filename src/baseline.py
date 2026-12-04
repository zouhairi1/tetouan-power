"""Modele de reference : copier la consommation de la veille a la meme heure.

C'est ce qu'un operateur peut faire sans aucun modele. Tout modele doit faire mieux, sinon il ne sert a rien.
Lancer depuis le dossier tetouan-power : python src/baseline.py
"""
import json
from pathlib import Path

import mlflow
import yaml

from commun import afficher, charger, connecter_mlflow, graphique_semaine, metriques

Path("reports").mkdir(exist_ok=True)
fenetre = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]
connecter_mlflow()
with mlflow.start_run(run_name="baseline-copier-hier"):
    mlflow.log_params({"modele": "copier la veille", "train_end": fenetre["train_end"], "test_end": fenetre["test_end"]})
    mets = {}
    for partie in ["test", "prod"]:
        df, _, _ = charger(partie)
        pred = df["hier"].to_numpy()
        mets.update(metriques(df, pred, partie))
        graphique_semaine(df, pred, f"Copier la veille - premiere semaine ({partie})", f"reports/baseline_{partie}.png")
        mlflow.log_artifact(f"reports/baseline_{partie}.png")
    mlflow.log_metrics(mets)
    json.dump(mets, open("reports/metrics_baseline.json", "w"), indent=2)
    print("baseline : copier la veille")
    afficher(mets)
