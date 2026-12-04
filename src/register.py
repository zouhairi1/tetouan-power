"""Choisit le meilleur modele (plus petite MAE de test), l'enregistre dans le registre MLflow
et lui donne l'alias "production".

Lancer depuis le dossier tetouan-power : python src/register.py
Ou, pour enregistrer un run precis (utilise par les flux Prefect) : python src/register.py <run_id>
"""
import sys

import mlflow
import yaml
from mlflow import MlflowClient

from commun import CANDIDATS, EXPERIENCE, NOM_MODELE, charger, connecter_mlflow, en_kw

connecter_mlflow()
client = MlflowClient()
if len(sys.argv) > 1:                                    # run impose : celui qui vient d'etre controle
    meilleur = client.get_run(sys.argv[1])
    print(f"run impose : {meilleur.info.run_name} {sys.argv[1]}")
else:
    # seulement les runs evalues sur la MEME periode de test : on ne compare pas une erreur de juin a une de juillet
    fenetre = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]
    exp = client.get_experiment_by_name(EXPERIENCE)
    runs = [r for r in client.search_runs([exp.experiment_id], order_by=["metrics.test_mae ASC"])
            if r.info.run_name in CANDIDATS and "test_mae" in r.data.metrics and "test_pic" in r.data.metrics
            and r.data.params.get("test_end") == fenetre["test_end"]]
    print("candidats (MAE test, kW) :")
    for r in runs:
        print(f"   {r.info.run_name:12s} {r.data.metrics['test_mae']:8.1f}   run {r.info.run_id}")
    meilleur = runs[0]
try:                                                     # deja en production ? on ne reenregistre pas
    actuel = client.get_model_version_by_alias(NOM_MODELE, "production")
    if actuel.run_id == meilleur.info.run_id:
        print(f"\ndeja en production : {NOM_MODELE} version {actuel.version} (run {actuel.run_id})")
        raise SystemExit(0)
except mlflow.exceptions.MlflowException:
    pass                                                 # pas encore de modele en production
version = mlflow.register_model(f"runs:/{meilleur.info.run_id}/model", NOM_MODELE)
client.set_registered_model_alias(NOM_MODELE, "production", version.version)
for cle in ("test_mae", "test_mape"):
    client.set_model_version_tag(NOM_MODELE, version.version, cle, meilleur.data.metrics[cle])
client.set_model_version_tag(NOM_MODELE, version.version, "modele", meilleur.data.params.get("modele", ""))

print(f"\nmeilleur : {meilleur.info.run_name} (MAE test {meilleur.data.metrics['test_mae']} kW)")
print(f"enregistre : {NOM_MODELE} version {version.version}, alias 'production'")

# verification : on recharge le modele par son alias
modele = mlflow.pyfunc.load_model(f"models:/{NOM_MODELE}@production")
df, X, _ = charger("test")
print(f"prevision de controle ({df['datetime'].iloc[0]}) : {en_kw(df.head(1), modele.predict(X.head(1)))[0]:.1f} kW, "
      f"reel : {df['conso'].iloc[0]:.1f} kW")
