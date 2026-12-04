"""Workflow Prefect declenche par la derive : surveiller -> (si derive) elargir la fenetre ->
donnees -> entrainer un challenger -> le comparer au champion en production -> promouvoir.

1. Evidently compare la production (juillet-aout) a l'entrainement (janvier-mai).
2. S'il y a derive, la fenetre d'entrainement est elargie pour inclure les donnees recentes
   (entrainement janvier-juin, test juillet, production aout) dans params.yaml.
3. Le pipeline DVC est rejoue, la baseline et les modeles sont reentraines.
4. Regle champion / challenger : le nouveau modele n'est promu que s'il bat, sur la MEME periode
   de test (juillet), la baseline ET le modele actuellement en production.
5. On relance Evidently sur la nouvelle production (aout) : la derive doit diminuer.
Lancer depuis le dossier tetouan-power : python flows/drift_retrain.py
"""
import json
import re
import sys

import mlflow
import numpy as np
from prefect import flow, get_run_logger, task

sys.path.insert(0, "src")
from commun import CANDIDATS, NOM_MODELE, charger, connecter_mlflow, en_kw   # noqa: E402
from retrain import donnees, lancer, notifier          # noqa: E402  (taches du flow de reentrainement)


@task
def surveiller(etiquette):
    lancer([sys.executable, "monitoring/drift.py", "prod"])
    d = json.load(open("reports/drift_prod.json"))
    get_run_logger().info(f"derive {etiquette} : {d['nb_colonnes_derive']}/{len(d['colonnes'])} variables "
                          f"({d['part_derive']:.0%}) -> {'DERIVE' if d['derive'] else 'stable'}")
    return d


@task
def elargir_fenetre(train_end, test_end, prod_end):
    texte = open("params.yaml", encoding="utf-8").read()
    for cle, val in [("train_end", train_end), ("test_end", test_end), ("prod_end", prod_end)]:
        texte = re.sub(rf'({cle}: )"[0-9-]+"', rf'\g<1>"{val}"', texte)   # garde les commentaires
    open("params.yaml", "w", encoding="utf-8").write(texte)
    get_run_logger().info(f"nouvelle fenetre : entrainement < {train_end}, test < {test_end}, "
                          f"production < {prod_end}")


@task
def entrainer_challenger():
    lancer([sys.executable, "src/baseline.py"])          # baseline recalculee sur la nouvelle fenetre
    lancer([sys.executable, "src/train.py"])             # extra-arbres + FLAML
    mets = {nom: json.load(open(f"reports/metrics_{nom}.json")) for nom in CANDIDATS}
    return min(mets.items(), key=lambda kv: kv[1]["test_mae"])


@task
def comparer_champion(challenger):
    nom, m = challenger
    log = get_run_logger()
    test, X, _ = charger("test")
    connecter_mlflow()
    champion = mlflow.pyfunc.load_model(f"models:/{NOM_MODELE}@production")
    mae_champion = round(float(np.mean(np.abs(test["conso"] - en_kw(test, champion.predict(X))))), 1)
    base = json.load(open("reports/metrics_baseline.json"))["test_mae"]
    log.info(f"meme periode de test : baseline {base} kW | champion (production) {mae_champion} kW | "
             f"challenger {nom} {m['test_mae']} kW")
    if m["test_mae"] >= base:
        raise ValueError(f"challenger {nom} ({m['test_mae']} kW) ne bat pas la baseline ({base} kW)")
    if m["test_mae"] >= mae_champion:
        raise ValueError(f"challenger {nom} ({m['test_mae']} kW) ne bat pas le champion ({mae_champion} kW) : "
                         "on garde le modele en production")
    log.info(f"challenger accepte : erreur reduite de {100 * (1 - m['test_mae'] / mae_champion):.1f} % "
             "par rapport au champion")
    return m["run_id"]


@task
def promouvoir_run(run_id):
    lancer([sys.executable, "src/register.py", run_id])
    lancer([sys.executable, "src/export_model.py"])


@flow(name="reentrainement-sur-derive", log_prints=True)
def reentrainement_sur_derive(train_end="2017-07-01", test_end="2017-08-01", prod_end="2017-09-01"):
    log = get_run_logger()
    avant = surveiller("avant")
    if not avant["derive"]:
        log.info("pas de derive : le modele en production est conserve, rien a faire")
        return
    elargir_fenetre(train_end, test_end, prod_end)
    donnees()
    challenger = entrainer_challenger()
    run_id = comparer_champion(challenger)
    promouvoir_run(run_id)
    notifier(challenger)
    surveiller("apres")


if __name__ == "__main__":
    reentrainement_sur_derive()
