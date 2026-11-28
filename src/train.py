"""Entraine une foret aleatoire et un modele FLAML (AutoML), les compare dans MLflow.

Chaque modele : un run MLflow avec ses parametres, ses metriques sur juin (test) et sur
juillet-aout (production simulee), deux graphiques et le modele lui-meme (pret a etre enregistre).
Lancer depuis le dossier tetouan-power : python src/train.py
"""
import json
import time

import mlflow
import mlflow.sklearn
import yaml
from flaml import AutoML
from sklearn.ensemble import RandomForestRegressor

from commun import CIBLE, FEATURES, charger, connecter_mlflow, graphique_semaine, metriques

P = yaml.safe_load(open("params.yaml"))["train"]
FENETRE = yaml.safe_load(open("params.yaml"))["prepare"]          # dates de decoupage utilisees
_, X_train, y_train = charger("train")


def foret():
    m = RandomForestRegressor(n_estimators=P["rf_n_estimators"], max_depth=P["rf_max_depth"],
                              n_jobs=-1, random_state=P["seed"]).fit(X_train, y_train)
    return m, {"modele": "RandomForestRegressor", "n_estimators": P["rf_n_estimators"],
               "max_depth": P["rf_max_depth"]}


def flaml():
    a = AutoML()
    a.fit(X_train, y_train, task="regression", metric=P["flaml_metric"], time_budget=-1,
          max_iter=P["flaml_max_iter"], seed=P["seed"], verbose=0,
          mlflow_logging=False)   # sinon FLAML cree 30 runs enfants et logue son modele en skops (echec)
    return a.model.estimator, {"modele": f"FLAML ({a.best_estimator})", "flaml_max_iter": P["flaml_max_iter"],
                               "flaml_metric": P["flaml_metric"], "meilleur_estimateur": a.best_estimator,
                               **{f"hp_{k}": v for k, v in a.best_config.items()}}


def entrainer(nom, fabrique):
    with mlflow.start_run(run_name=nom) as run:
        debut = time.perf_counter()
        modele, params = fabrique()
        duree = time.perf_counter() - debut
        mlflow.log_params({**params, "cible": CIBLE, "train_end": FENETRE["train_end"],
                           "test_end": FENETRE["test_end"], "seed": P["seed"]})
        mets = {"duree_entrainement_s": round(duree, 1)}
        for partie in ["test", "prod"]:
            df, X, y = charger(partie)
            pred = modele.predict(X)
            mets.update(metriques(y, pred, partie))
            png = f"reports/{nom}_{partie}.png"
            graphique_semaine(df, pred, f"{nom} - premiere semaine ({partie})", png)
            mlflow.log_artifact(png)
        mlflow.log_metrics(mets)
        mlflow.sklearn.log_model(modele, name="model", input_example=X_train.head(3),
                                 serialization_format="cloudpickle")   # skops refuse LightGBM (TP 6)
        json.dump({"run_id": run.info.run_id, **params, **mets},
                  open(f"reports/metrics_{nom}.json", "w"), indent=2, default=str)
        print(f"{nom:8s} {params['modele']:28s} entraine en {duree:5.1f} s")
        for partie in ["test", "prod"]:
            print(f"   {partie:5s} : MAE {mets[partie + '_mae']:7.1f} kW | RMSE {mets[partie + '_rmse']:7.1f} kW | "
                  f"R2 {mets[partie + '_r2']:.4f} | MAPE {mets[partie + '_mape']:5.2f} %")
        print(f"   run MLflow : {run.info.run_id}")
        return mets


connecter_mlflow()
print("variables :", FEATURES)
resultats = {nom: entrainer(nom, f) for nom, f in [("foret", foret), ("flaml", flaml)]}
base = json.load(open("reports/metrics_baseline.json"))
print("\nComparaison (MAE en kW, plus petit = meilleur)")
print(f"   {'modele':10s} {'test':>8s} {'prod':>8s}")
print(f"   {'baseline':10s} {base['test_mae']:8.1f} {base['prod_mae']:8.1f}")
for nom, m in resultats.items():
    print(f"   {nom:10s} {m['test_mae']:8.1f} {m['prod_mae']:8.1f}")
