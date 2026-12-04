"""Compare toutes les methodes de prevision, pour les trois zones de Tetouan.

Regle du jeu : a minuit, on prevoit les 24 heures qui suivent. Le modele ne voit donc que la
consommation des jours precedents, le calendrier et la meteo du jour.

  1. CHOIX   : avril, mai et juin, chacun prevu avec les mois d'avant (janvier -> mois precedent).
  2. CONTROLE: entrainement janvier-juin, puis juillet, aout et septembre-decembre.
               Ces mois ne servent jamais a choisir.

Sortie : reports/comparaison_modeles.json
Lancer depuis le dossier tetouan-power : python src/comparer.py
"""
import json
import time
import warnings

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from prepare import RAW, ajouter_temps, charger, nettoyer

warnings.filterwarnings("ignore")
ZONES = ["zone1", "zone2", "zone3"]
CALENDRIER = ["hour", "hour_sin", "hour_cos", "dayofweek", "is_weekend"]
METEO = ["temperature", "humidity", "wind_speed", "general_diffuse_flows", "diffuse_flows"]
ECARTS_METEO = ["d_temperature", "d_humidity"]                       # meteo du jour - meteo d'hier
PASSE = ["r_2j", "r_7j", "r_moy7", "d_niveau", "d_minuit"]           # consommation passee, relative a hier
ANCIEN = METEO + CALENDRIER                                          # variables du modele actuel
J = 144                                                              # mesures par jour


def variables(df, zone):
    """Ajoute le passe de la consommation. Tout est connu a minuit, avant la journee a prevoir."""
    d = df.copy()
    y = d[zone]
    d["hier"], d["semaine"] = y.shift(J), y.shift(7 * J)
    d["moy7"] = sum(y.shift(k * J) for k in range(1, 8)) / 7
    d["r_2j"], d["r_7j"], d["r_moy7"] = y.shift(2 * J) - d.hier, d.semaine - d.hier, d.moy7 - d.hier
    jour = d["datetime"].dt.normalize()
    moyenne, derniere = y.groupby(jour).mean(), y.groupby(jour).last()
    d["d_niveau"] = jour.map(moyenne.shift(1) - moyenne.shift(2))    # hier a-t-il depasse avant-hier ?
    d["d_minuit"] = jour.map(derniere.shift(1) - derniere.shift(2))
    d["d_temperature"] = d.temperature - d.temperature.shift(J)
    d["d_humidity"] = d.humidity - d.humidity.shift(J)
    return d


# fabriques : un modele neuf a chaque entrainement
def ridge():
    return make_pipeline(StandardScaler(), RidgeCV(np.logspace(-1, 4, 11)))


def foret():
    return RandomForestRegressor(300, min_samples_leaf=40, max_features=0.5, n_jobs=-1, random_state=42)


def arbres():
    return ExtraTreesRegressor(300, min_samples_leaf=30, max_features=0.6, n_jobs=-1, random_state=42)


def boosting():
    return HistGradientBoostingRegressor(loss="absolute_error", learning_rate=0.05, max_iter=200,
                                         min_samples_leaf=200, random_state=42)


def lightgbm():
    return LGBMRegressor(objective="mae", n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300,
                         subsample=0.7, subsample_freq=1, colsample_bytree=0.7, verbose=-1, random_state=42)


def foret_actuelle():
    return RandomForestRegressor(200, max_depth=20, n_jobs=-1, random_state=42)


TOUT = CALENDRIER + METEO + ECARTS_METEO + PASSE
SANS_METEO = CALENDRIER + PASSE
# nom : (fabriques a moyenner, variables, cible relative a hier ?)
MODELES = {
    "modele actuel (heure + meteo)": ([foret_actuelle], ANCIEN, False),
    "foret + consommation passee": ([foret], TOUT + ["hier", "semaine", "moy7"], False),
    "ecart a hier : lineaire": ([ridge], TOUT, True),
    "ecart a hier : foret": ([foret], TOUT, True),
    "ecart a hier : extra-arbres": ([arbres], TOUT, True),
    "ecart a hier : boosting": ([boosting], TOUT, True),
    "ecart a hier : LightGBM": ([lightgbm], TOUT, True),
    "ecart a hier : foret sans meteo": ([foret], SANS_METEO, True),
    "ecart a hier : LightGBM sans meteo": ([lightgbm], SANS_METEO, True),
    "ecart a hier : moyenne foret + LightGBM": ([foret, lightgbm], TOUT, True),
    "ecart a hier : moyenne lineaire + foret + LightGBM": ([ridge, foret, lightgbm], TOUT, True),
}
SIMPLES = {"copier hier": "hier", "copier la semaine derniere": "semaine", "moyenne des 7 derniers jours": "moy7"}


def prevoir(nom, train, test, zone):
    if nom in SIMPLES:
        return test[SIMPLES[nom]].to_numpy()
    if nom == "moyenne par heure":
        return test["hour"].map(train.groupby("hour")[zone].mean()).to_numpy()
    fabriques, cols, relatif = MODELES[nom]
    cible = train[zone] - train.hier if relatif else train[zone]
    p = np.mean([f().fit(train[cols], cible).predict(test[cols]) for f in fabriques], axis=0)
    return p + test.hier.to_numpy() if relatif else p


def mesurer(test, p, zone):
    y = test[zone].to_numpy()
    q = pd.DataFrame({"jour": test["datetime"].dt.date.to_numpy(), "y": y, "p": p}).groupby("jour").max()
    return {"mape": float(np.mean(np.abs((y - p) / y)) * 100), "mae": float(np.mean(np.abs(y - p))),
            "pic_kw": float((q.p - q.y).abs().mean()), "pic_biais": float((q.p - q.y).mean())}


def entre(d, a, b):
    return d[(d["datetime"] >= a) & (d["datetime"] < b)]


CHOIX = [("2017-04-01", "2017-05-01"), ("2017-05-01", "2017-06-01"), ("2017-06-01", "2017-07-01")]
CONTROLE = {"juillet": ("2017-07-01", "2017-08-01"), "aout": ("2017-08-01", "2017-09-01"),
            "sept-dec": ("2017-09-01", "2017-12-31")}


def main():
    df = ajouter_temps(nettoyer(charger(RAW)))
    noms, res = ["moyenne par heure", *SIMPLES, *MODELES], {}
    for zone in ZONES:
        d = variables(df, zone).dropna().reset_index(drop=True)
        res[zone] = {}
        for nom in noms:
            t0 = time.perf_counter()
            plis = [mesurer(entre(d, a, b), prevoir(nom, entre(d, "2017", a), entre(d, a, b), zone), zone) for a, b in CHOIX]
            r = {"choix": {k: float(np.mean([x[k] for x in plis])) for k in plis[0]}}
            train, futur = entre(d, "2017", "2017-07-01"), entre(d, "2017-07-01", "2018")
            p = prevoir(nom, train, futur, zone)
            for periode, (a, b) in CONTROLE.items():
                m = ((futur["datetime"] >= a) & (futur["datetime"] < b)).to_numpy()
                r[periode] = mesurer(futur[m], p[m], zone)
            res[zone][nom] = r
            print(f"{zone} {nom:52s} choix {r['choix']['mape']:5.2f} % | "
                  + " | ".join(f"{k} {r[k]['mape']:5.2f}" for k in CONTROLE)
                  + f" | pic aout {r['aout']['pic_kw']:5.0f} kW | {time.perf_counter() - t0:4.0f} s", flush=True)
        print(f"==> {zone} : meilleur au choix = {min(noms, key=lambda n: res[zone][n]['choix']['mae'])}\n", flush=True)
    moyenne = {n: float(np.mean([res[z][n]["choix"]["mape"] for z in ZONES])) for n in noms}
    print("Classement, moyenne des 3 zones sur les mois de choix :")
    for n in sorted(noms, key=moyenne.get):
        print(f"   {moyenne[n]:5.2f} %  {n}")
    json.dump({"resultats": res, "classement": moyenne, "gagnant": min(noms, key=moyenne.get)},
              open("reports/comparaison_modeles.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()
