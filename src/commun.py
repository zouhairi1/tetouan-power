"""Module commun des scripts d'entrainement : donnees preparees, metriques, connexion MLflow."""
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mlflow
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from variables import FEATURES, en_kw  # noqa: F401  (reexportes pour les autres scripts)

os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "20")   # une requete bloquee est relancee apres 20 s, pas 120
DOSSIER = Path("data/prepared")
CIBLE = "ecart"                                          # ecart relatif a la veille (voir variables.py)
EXPERIENCE = "tetouan-power"
NOM_MODELE = "tetouan-power"                             # nom dans le registre MLflow
CANDIDATS = ["extra_arbres", "flaml"]                    # modeles entraines par train.py


def charger(partie):
    """Renvoie (df, X, y) pour 'train', 'test' ou 'prod'."""
    df = pd.read_csv(DOSSIER / f"{partie}.csv", parse_dates=["datetime"])
    return df, df[FEATURES], df[CIBLE]


def metriques(df, pred, prefixe):
    """pred en kW. MAE et RMSE en kW, R2, MAPE en %, erreur moyenne sur le pic du jour en kW."""
    y = df["conso"].to_numpy()
    pics = df.assign(pred=pred).groupby([df["zone"], df["datetime"].dt.date])[["conso", "pred"]].max()
    res = {
        f"{prefixe}_mae": round(float(mean_absolute_error(y, pred)), 1),
        f"{prefixe}_rmse": round(float(np.sqrt(mean_squared_error(y, pred))), 1),
        f"{prefixe}_r2": round(float(r2_score(y, pred)), 4),
        f"{prefixe}_mape": round(float(np.mean(np.abs((y - pred) / y)) * 100), 2),
        f"{prefixe}_pic": round(float((pics["pred"] - pics["conso"]).abs().mean()), 1),
    }
    for zone in (1, 2, 3):
        m = (df["zone"] == zone).to_numpy()
        res[f"{prefixe}_mape_zone{zone}"] = round(float(np.mean(np.abs((y[m] - pred[m]) / y[m])) * 100), 2)
    return res


def afficher(mets):
    for partie in ["test", "prod"]:
        print(f"   {partie:5s} : MAE {mets[partie + '_mae']:7.1f} kW | R2 {mets[partie + '_r2']:.4f} | MAPE {mets[partie + '_mape']:5.2f} % "
              f"(zones {' / '.join(str(mets[f'{partie}_mape_zone{z}']) for z in (1, 2, 3))}) | pic du jour {mets[partie + '_pic']:6.1f} kW")


def connecter_mlflow():
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://127.0.0.1:5000"))
    mlflow.set_experiment(EXPERIENCE)


def graphique_semaine(df, pred, titre, chemin):
    """Courbe reelle vs prevue de la zone 1 sur les 7 premiers jours de la periode."""
    debut = df["datetime"].min()
    m = (df["zone"] == 1) & (df["datetime"] < debut + pd.Timedelta(days=7))
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(df.loc[m, "datetime"], df.loc[m, "conso"], label="reel", lw=1.2)
    ax.plot(df.loc[m, "datetime"], np.asarray(pred)[m.to_numpy()], label="prevu", lw=1.2)
    ax.set_title(titre); ax.set_ylabel("zone 1 (kW)"); ax.legend()
    fig.tight_layout(); fig.savefig(chemin, dpi=110); plt.close(fig)
