"""Choisit le meilleur modele (plus petite MAE sur juin), l'enregistre dans le registre MLflow
et lui donne l'alias "production".

Lancer depuis le dossier tetouan-power : python src/register.py
Ou, pour enregistrer un run precis (utilise par le flow de derive) : python src/register.py <run_id>
"""
import sys

import mlflow
from mlflow import MlflowClient

from commun import EXPERIENCE, connecter_mlflow

NOM_MODELE = "tetouan-power-zone1"

connecter_mlflow()
client = MlflowClient()
exp = client.get_experiment_by_name(EXPERIENCE)
# seuls les runs qui contiennent un modele (la baseline n'en a pas), et evalues sur la MEME periode
# de test que la fenetre actuelle : on ne compare pas une erreur de juin a une erreur de juillet
import yaml
fenetre = yaml.safe_load(open("params.yaml"))["prepare"]
runs = [r for r in client.search_runs([exp.experiment_id], order_by=["metrics.test_mae ASC"])
        if r.info.run_name in ("foret", "flaml") and "test_mae" in r.data.metrics
        and r.data.params.get("test_end") == fenetre["test_end"]]
print("candidats (MAE test, kW) :")
for r in runs:
    print(f"   {r.info.run_name:6s} {r.data.metrics['test_mae']:8.1f}   run {r.info.run_id}")

meilleur = runs[0]
if len(sys.argv) > 1:                                    # run impose (fenetre d'entrainement changee :
    meilleur = client.get_run(sys.argv[1])               # les MAE d'autres periodes ne se comparent pas)
    print(f"run impose : {meilleur.info.run_name} {sys.argv[1]}")
try:                                                     # deja en production ? on ne reenregistre pas
    actuel = client.get_model_version_by_alias(NOM_MODELE, "production")
    if actuel.run_id == meilleur.info.run_id:
        print(f"\ndeja en production : {NOM_MODELE} version {actuel.version} (run {actuel.run_id})")
        raise SystemExit(0)
except mlflow.exceptions.MlflowException:
    pass                                                 # pas encore de modele en production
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
print(f"prevision de controle ({exemple['datetime'].iloc[0]}) :", round(float(modele.predict(exemple[FEATURES])[0]), 1),
      "kW, reel :", round(float(exemple['zone1'].iloc[0]), 1), "kW")
