"""Workflow Prefect de reentrainement : donnees -> entrainement -> regle de qualite -> promotion.

Chaque etape est une tache observable dans l'interface Prefect. Le workflow s'arrete
(etat Failed) si les donnees sont invalides ou si le nouveau modele ne respecte pas la regle de
qualite : aucun modele n'est alors promu.
Lancer depuis le dossier tetouan-power : python flows/retrain.py
"""
import json
import os
import subprocess
import sys

import yaml
from prefect import flow, get_run_logger, task


def lancer(commande):
    """Execute une commande du projet ; leve une erreur si elle echoue."""
    # UTF-8 force : sous Windows, la sortie redirigee est en cp1252 et MLflow y ecrit un emoji (plantage)
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    get_run_logger().info(r.stdout[-1200:])
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(commande)} a echoue :\n{r.stderr[-800:]}")


@task(retries=2, retry_delay_seconds=10)               # erreur passagere (fichier verrouille...) : on reessaie
def donnees():
    lancer(["dvc", "repro"])                            # prepare + validate (46 controles)
    v = json.load(open("reports/validation.json"))
    get_run_logger().info(f"validation : {v['nb_controles']} controles, {v['nb_echecs']} echec(s)")


@task(retries=1, retry_delay_seconds=15)                # MLflow peut tarder a repondre juste apres son demarrage
def entrainer():
    lancer([sys.executable, "src/baseline.py"])         # copier la veille : l'erreur a battre
    lancer([sys.executable, "src/train.py"])            # extra-arbres + FLAML, journalises dans MLflow
    mets = {nom: json.load(open(f"reports/metrics_{nom}.json")) for nom in ["extra_arbres", "flaml"]}
    return min(mets.items(), key=lambda kv: kv[1]["test_mae"])   # (nom, metriques) du meilleur


@task
def controler(meilleur):                                 # pas de reessai : une decision ne change pas
    nom, m = meilleur
    seuil = yaml.safe_load(open("params.yaml", encoding="utf-8"))["quality"]["max_test_mape"]
    base = json.load(open("reports/metrics_baseline.json"))
    log = get_run_logger()
    if m["test_mae"] >= base["test_mae"]:
        raise ValueError(f"{nom} : MAE {m['test_mae']} kW ne bat pas la baseline ({base['test_mae']} kW)")
    if m["test_mape"] > seuil:
        raise ValueError(f"{nom} : MAPE {m['test_mape']} % > seuil {seuil} % : modele refuse")
    log.info(f"{nom} : MAE {m['test_mae']} kW < baseline {base['test_mae']} kW et "
             f"MAPE {m['test_mape']} % <= {seuil} % : modele accepte")


@task
def promouvoir(meilleur):
    # on enregistre EXACTEMENT le run qui vient d'etre entraine et controle (pas le "meilleur de tous
    # les temps", dont l'erreur a pu etre mesuree sur une autre periode de test)
    lancer([sys.executable, "src/register.py", meilleur[1]["run_id"]])
    lancer([sys.executable, "src/export_model.py"])    # fichiers lus par l'API a son prochain demarrage


@task
def notifier(meilleur):
    nom, m = meilleur
    get_run_logger().info(f"NOTIFICATION equipe : modele {nom} en production, "
                          f"MAE test {m['test_mae']} kW, MAPE {m['test_mape']} %")


@flow(name="reentrainement-tetouan", log_prints=True)
def reentrainement():
    donnees()
    meilleur = entrainer()
    controler(meilleur)
    promouvoir(meilleur)
    notifier(meilleur)


if __name__ == "__main__":
    reentrainement()
