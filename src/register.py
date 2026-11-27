"""Choisit le meilleur modele (plus petite MAE sur juin), l'enregistre dans le registre MLflow
et lui donne l'alias "production".

Lancer depuis le dossier tetouan-power : python src/register.py
"""
import mlflow
from mlflow import MlflowClient

from commun import EXPERIENCE, connecter_mlflow

NOM_MODELE = "tetouan-power-zone1"

connecter_mlflow()
client = MlflowClient()
exp = client.get_experiment_by_name(EXPERIENCE)
# seuls les runs qui contiennent un modele (la baseline n'en a pas)
runs = [r for r in client.search_runs([exp.experiment_id], order_by=["metrics.test_mae ASC"])
        if r.info.run_name in ("foret", "flaml") and "test_mae" in r.data.metrics]
print("candidats (MAE test, kW) :")
for r in runs:
    print(f"   {r.info.run_name:6s} {r.data.metrics['test_mae']:8.1f}   run {r.info.run_id}")

meilleur = runs[0]
version = mlflow.register_model(f"runs:/{meilleur.info.run_id}/model", NOM_MODELE)
client.set_registered_model_alias(NOM_MODELE, "production", version.version)
client.set_model_version_tag(NOM_MODELE, version.version, "test_mae", meilleur.data.metrics["test_mae"])
client.set_model_version_tag(NOM_MODELE, version.version, "modele", meilleur.data.params.get("modele", ""))

print(f"\nmeilleur : {meilleur.info.run_name} (MAE test {meilleur.data.metrics['test_mae']} kW)")
print(f"enregistre : {NOM_MODELE} version {version.version}, alias 'production'")

# verification : on recharge le modele par son alias, comme le fera l'API
modele = mlflow.pyfunc.load_model(f"models:/{NOM_MODELE}@production")
import pandas as pd
exemple = pd.read_csv("data/prepared/test.csv").head(1)
from commun import FEATURES
print("prevision de controle (1er juin 00:00) :", round(float(modele.predict(exemple[FEATURES])[0]), 1),
      "kW, reel :", round(float(exemple['zone1'].iloc[0]), 1), "kW")
