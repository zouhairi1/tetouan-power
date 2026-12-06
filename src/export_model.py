"""Exporte le modele "production" du registre MLflow vers models/ pour l'API.

L'API charge ces fichiers : elle ne depend donc pas du serveur MLflow pour fonctionner (TP 6).
- models/model.pkl       : le modele
- models/model_info.json : version, erreur, et marge de chaque heure (90 % des erreurs de juillet et aout 2017)
- models/secours.pkl     : modele de secours (depuis avant-hier), dernier run "secours_j2" de train.py
- models/mesures_demo.csv: mesures de demonstration (juillet-aout 2017), chargees au premier demarrage de l'API
Lancer depuis le dossier tetouan-power : python src/export_model.py
"""
import json
from pathlib import Path

import joblib
import pandas as pd
import mlflow
import mlflow.sklearn
import yaml
from mlflow import MlflowClient

from commun import FEATURES, NOM_MODELE, charger, connecter_mlflow, en_kw
from prepare import RAW, charger as charger_brut, nettoyer
from variables import ZONES

PARAMS = yaml.safe_load(open("params.yaml", encoding="utf-8"))


def marges(df, pred):
    """Pour chaque zone et pour la ville : 24 marges (une par heure), en proportion de la consommation habituelle."""
    d = df[["datetime", "zone", "conso", "niveau"]].assign(pred=pred)
    d["zone"] = d["zone"].map(lambda z: ZONES[z - 1])
    ville = d.groupby("datetime", as_index=False)[["conso", "niveau", "pred"]].sum().assign(zone="ville")
    res = {}
    for zone, g in [*d.groupby("zone"), ("ville", ville)]:
        erreur = (g["conso"] - g["pred"]).abs() / g["niveau"]
        res[zone] = erreur.groupby(g["datetime"].dt.hour).quantile(PARAMS["service"]["confiance"]).round(4).tolist()
    return res


connecter_mlflow()
version = MlflowClient().get_model_version_by_alias(NOM_MODELE, "production")
modele = mlflow.sklearn.load_model(f"models:/{NOM_MODELE}@production")    # l'objet scikit-learn
Path("models").mkdir(exist_ok=True)
joblib.dump(modele, "models/model.pkl", compress=3)     # compresse : memes predictions, fichier bien plus petit

# marges : juillet (test) ET aout (prod). Version 3 : juillet seul donnait une marge trop etroite en zone 3
# (77 % des mesures de septembre a decembre dedans au lieu de 90 %)
calibrage = pd.concat([charger("test")[0], charger("prod")[0]], ignore_index=True)
secours = json.load(open("reports/metrics_secours_j2.json"))
joblib.dump(mlflow.sklearn.load_model(f"runs:/{secours['run_id']}/model"), "models/secours.pkl", compress=3)
info = {"nom": NOM_MODELE, "version": version.version, "run_id": version.run_id,
        "type": type(modele).__name__, "variables": FEATURES,
        "test_mae": float(version.tags["test_mae"]), "test_mape": float(version.tags["test_mape"]),
        "confiance": PARAMS["service"]["confiance"], "correction": PARAMS["service"]["correction"],
        "secours_run_id": secours["run_id"],
        "marges": marges(calibrage, en_kw(calibrage, modele.predict(calibrage[FEATURES])))}
json.dump(info, open("models/model_info.json", "w"), indent=2)

demo = nettoyer(charger_brut(RAW))[["datetime", *ZONES]]
p = PARAMS["prepare"]
demo = demo[(demo["datetime"] >= p["train_end"]) & (demo["datetime"] < p["prod_end"])].round(1)   # jamais vues a l'entrainement
demo.to_csv("models/mesures_demo.csv", index=False)
print(f"exporte : {NOM_MODELE} version {version.version} ({info['type']}) -> models/model.pkl "
      f"({Path('models/model.pkl').stat().st_size / 1e6:.1f} Mo), {len(demo)} mesures de demonstration")
