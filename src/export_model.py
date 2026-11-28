"""Exporte le modele "production" du registre MLflow vers models/model.pkl pour l'API.

L'API charge ce fichier : elle ne depend donc pas du serveur MLflow pour fonctionner (TP 6).
Ecrit aussi models/model_info.json (version, run, MAE) : l'API l'affiche sur /v1/model-info.
Lancer depuis le dossier tetouan-power : python src/export_model.py
"""
import json
from pathlib import Path

import joblib
import mlflow
import mlflow.sklearn
from mlflow import MlflowClient

from commun import FEATURES, connecter_mlflow

NOM_MODELE = "tetouan-power-zone1"

connecter_mlflow()
version = MlflowClient().get_model_version_by_alias(NOM_MODELE, "production")
modele = mlflow.sklearn.load_model(f"models:/{NOM_MODELE}@production")    # l'objet scikit-learn

Path("models").mkdir(exist_ok=True)
joblib.dump(modele, "models/model.pkl", compress=3)     # compresse : memes predictions, fichier bien plus petit
info = {"nom": NOM_MODELE, "version": version.version, "run_id": version.run_id,
        "type": type(modele).__name__, "variables": FEATURES,
        "test_mae": version.tags.get("test_mae")}
json.dump(info, open("models/model_info.json", "w"), indent=2)
taille = Path("models/model.pkl").stat().st_size / 1e6
print(f"exporte : {NOM_MODELE} version {version.version} ({info['type']}) -> models/model.pkl ({taille:.1f} Mo)")
print("infos   :", info)
