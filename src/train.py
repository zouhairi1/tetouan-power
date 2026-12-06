"""Entraine un modele d'extra-arbres et un modele FLAML (AutoML), les compare dans MLflow.

Chaque modele prevoit les trois zones. Un run MLflow par modele, avec ses parametres, ses metriques
sur la periode de test et sur la production simulee, deux graphiques et le modele lui-meme.
Version 3 : un modele de secours (horizon 2, depuis avant-hier) est aussi appris, dans son propre run ;
l'API s'en sert seulement quand les mesures d'hier manquent.
Lancer depuis le dossier tetouan-power : python src/train.py
"""
import json
import time

import mlflow
import mlflow.sklearn
import yaml
from flaml import AutoML
from sklearn.ensemble import ExtraTreesRegressor

import pandas as pd

from commun import DOSSIER, FEATURES, afficher, charger, connecter_mlflow, en_kw, graphique_semaine, metriques
from variables import FEATURES_SECOURS

PARAMS = yaml.safe_load(open("params.yaml", encoding="utf-8"))
P, FENETRE = PARAMS["train"], PARAMS["prepare"]          # dates de decoupage utilisees
train, X_train, y_train = charger("train")


def extra_arbres():
    m = ExtraTreesRegressor(n_estimators=P["et_n_estimators"], min_samples_leaf=P["et_min_samples_leaf"],
                            max_features=P["et_max_features"], n_jobs=-1, random_state=P["seed"]).fit(X_train, y_train)
    return m, {"modele": "ExtraTreesRegressor", "n_estimators": P["et_n_estimators"],
               "min_samples_leaf": P["et_min_samples_leaf"], "max_features": P["et_max_features"]}


def flaml():
    ordre = train["datetime"].argsort(kind="stable")     # du passe vers le futur : pas de melange des dates
    a = AutoML()
    a.fit(X_train.iloc[ordre], y_train.iloc[ordre], task="regression", metric=P["flaml_metric"], time_budget=-1,
          max_iter=P["flaml_max_iter"], seed=P["seed"], verbose=0, eval_method="cv", split_type="time", n_splits=3,
          estimator_list=["lgbm", "extra_tree", "rf", "xgboost"],
          mlflow_logging=False)   # sinon FLAML cree 30 runs enfants et logue son modele en skops (echec)
    return a.model.estimator, {"modele": f"FLAML ({a.best_estimator})", "flaml_max_iter": P["flaml_max_iter"],
                               "flaml_metric": P["flaml_metric"], "meilleur_estimateur": a.best_estimator,
                               **{f"hp_{k}": v for k, v in a.best_config.items()}}


def entrainer(nom, fabrique):
    with mlflow.start_run(run_name=nom) as run:
        debut = time.perf_counter()
        modele, params = fabrique()
        duree = time.perf_counter() - debut
        mlflow.log_params({**params, "cible": "ecart a la veille, 3 zones", "train_end": FENETRE["train_end"],
                           "test_end": FENETRE["test_end"], "seed": P["seed"]})
        mets = {"duree_entrainement_s": round(duree, 1)}
        for partie in ["test", "prod"]:
            df, X, _ = charger(partie)
            pred = en_kw(df, modele.predict(X))
            mets.update(metriques(df, pred, partie))
            png = f"reports/{nom}_{partie}.png"
            graphique_semaine(df, pred, f"{nom} - premiere semaine ({partie})", png)
            mlflow.log_artifact(png)
        mlflow.log_metrics(mets)
        mlflow.sklearn.log_model(modele, name="model", input_example=X_train.head(3),
                                 pip_requirements="requirements.txt",        # sinon MLflow les recherche a chaque fois (15 a 30 s)
                                 serialization_format="cloudpickle")   # skops refuse LightGBM (TP 6)
        json.dump({"run_id": run.info.run_id, **params, **mets},
                  open(f"reports/metrics_{nom}.json", "w"), indent=2, default=str)
        print(f"{nom:12s} {params['modele']:22s} entraine en {duree:5.1f} s, run {run.info.run_id}")
        afficher(mets)
        return mets


def secours():
    """Modele de secours : memes reglages que extra_arbres, Tetouan seulement, prevision depuis avant-hier."""
    app, test = (pd.read_csv(DOSSIER / f"secours_{p}.csv", parse_dates=["datetime"]) for p in ("train", "test"))
    with mlflow.start_run(run_name="secours_j2") as run:
        m = ExtraTreesRegressor(n_estimators=P["et_n_estimators"], min_samples_leaf=P["et_min_samples_leaf"],
                                max_features=P["et_max_features"], n_jobs=-1, random_state=P["seed"])
        m.fit(app[FEATURES_SECOURS], app["ecart"])
        mets = metriques(test, en_kw(test, m.predict(test[FEATURES_SECOURS])), "test")
        mlflow.log_params({"modele": "ExtraTreesRegressor", "cible": "ecart a avant-hier (horizon 2)",
                           "usage": "secours, quand les mesures d'hier manquent", "train_end": FENETRE["train_end"]})
        mlflow.log_metrics(mets)
        mlflow.sklearn.log_model(m, name="model", input_example=app[FEATURES_SECOURS].head(3),
                                 pip_requirements="requirements.txt", serialization_format="cloudpickle")
        json.dump({"run_id": run.info.run_id, **mets}, open("reports/metrics_secours_j2.json", "w"), indent=2)
        print(f"secours_j2   modele de secours (avant-hier), run {run.info.run_id} : test MAPE {mets['test_mape']} %")


if __name__ == "__main__":
    connecter_mlflow()
    print("variables :", FEATURES)
    resultats = {f.__name__: entrainer(f.__name__, f) for f in (extra_arbres, flaml)}
    secours()
    base = json.load(open("reports/metrics_baseline.json"))
    print("\nComparaison (MAE en kW, plus petit = meilleur)")
    for nom, m in {"copier hier": base, **resultats}.items():
        print(f"   {nom:13s} test {m['test_mae']:7.1f}   prod {m['prod_mae']:7.1f}")
