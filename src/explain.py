"""Explications SHAP du modele en production (TP 8) : pourquoi le modele s'ecarte-t-il de la veille ?

La prevision = consommation de la veille a la meme heure + ecart prevu par le modele.
SHAP decompose cet ecart, en kW :
- local  : le pic de la periode de test (zone 1), avec la verification d'efficacite (base + somme = prevision) ;
- global : importance moyenne de chaque famille de variables ;
- dependance : effet de la semaine precedente.
Sorties : reports/shap_pic.png, shap_global.png, shap_semaine.png, shap.json
Lancer depuis le dossier tetouan-power : python src/explain.py
"""
import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import yaml

from variables import FEATURES, en_kw

P = yaml.safe_load(open("params.yaml", encoding="utf-8"))["explain"]
INFO = json.load(open("models/model_info.json"))
FAMILLES = {"heure": ["hour", "hour_sin", "hour_cos"], "jour": ["dayofweek", "is_weekend"],
            "jours_precedents": ["r_2j", "r_7j", "r_moy7"], "tendance": ["d_niveau", "d_minuit"], "zone": ["zone"],
            "calendrier_marocain": ["ferie", "veille_ferie", "ramadan", "veille_ramadan"]}

modele = joblib.load("models/model.pkl")
test = pd.read_csv("data/prepared/test.csv", parse_dates=["datetime"])
explainer = shap.TreeExplainer(modele)                   # exact pour les arbres


def en_familles(valeurs):
    return pd.Series({f: float(sum(valeurs[FEATURES.index(v)] for v in cols)) for f, cols in FAMILLES.items()})


# --- 1. explication locale : le pic de la zone 1 ---
ligne = test.loc[[test.loc[test["zone"] == 1, "conso"].idxmax()]]
e = explainer(ligne[FEATURES])[0]
niveau, hier = float(ligne["niveau"].iloc[0]), float(ligne["hier"].iloc[0])
prevision = float(en_kw(ligne, modele.predict(ligne[FEATURES]))[0])
contrib = (en_familles(e.values) * niveau).sort_values(key=abs, ascending=False)
base = float(np.ravel(e.base_values)[0]) * niveau
print(f"--- pic : {ligne['datetime'].iloc[0]}, zone 1, reel {ligne['conso'].iloc[0]:.0f} kW")
print(f"veille a la meme heure : {hier:8.0f} kW\necart moyen du modele  : {base:+8.0f} kW")
for nom, kw in contrib.items():
    print(f"   {nom:18s} {kw:+8.0f} kW")
print(f"total                  : {hier + base + contrib.sum():8.0f} kW = prevision {prevision:.0f} kW")
etapes = pd.Series({"veille": hier, "ecart moyen": base, **contrib})
cumul = etapes.cumsum().shift(1).fillna(0)
fig, ax = plt.subplots(figsize=(8, 4))
noms = list(etapes.index) + ["prevision"]
ax.barh(noms, list(etapes) + [prevision], left=list(cumul) + [0],
        color=["grey"] + ["#00855f" if v >= 0 else "#b4441f" for v in etapes.iloc[1:]] + ["#14302a"])
ax.set_xlim(min(hier, prevision) * 0.93, max(hier, prevision) * 1.03); ax.invert_yaxis()
ax.set_xlabel("kW"); ax.set_title(f"Pourquoi {prevision:.0f} kW le {ligne['datetime'].iloc[0]:%d/%m a %H:%M} ?")
fig.tight_layout(); fig.savefig("reports/shap_pic.png", dpi=110); plt.close(fig)

# --- 2. explication globale ---
echantillon = test.sample(P["n_global"], random_state=P["seed"])
sv = explainer(echantillon[FEATURES])
kw = sv.values * echantillon["niveau"].to_numpy()[:, None]           # contributions en kW
imp = pd.DataFrame({f: kw[:, [FEATURES.index(v) for v in c]].sum(1) for f, c in FAMILLES.items()}).abs().mean().sort_values(ascending=False)
part = imp / imp.sum()
print(f"\n--- importance globale ({P['n_global']} mesures)")
for nom, v in imp.items():
    print(f"   {nom:18s} {v:6.0f} kW  ({part[nom]:.0%})")
shap.plots.beeswarm(sv, show=False)
plt.title("Effet de chaque variable sur l'ecart a la veille (SHAP)")
plt.tight_layout(); plt.savefig("reports/shap_global.png", dpi=110); plt.close("all")

# --- 3. dependance : ce que la semaine passee apporte ---
fig, ax = plt.subplots(figsize=(7, 4.5))
pts = ax.scatter(echantillon["r_7j"] * 100, kw[:, FEATURES.index("r_7j")], c=echantillon["hour"], cmap="twilight", s=22)
ax.axhline(0, color="grey", lw=0.8)
ax.set_xlabel("meme jour la semaine derniere, par rapport a hier (%)"); ax.set_ylabel("effet sur la prevision (kW)")
fig.colorbar(pts, label="heure de la journee")
fig.tight_layout(); fig.savefig("reports/shap_semaine.png", dpi=110); plt.close(fig)

json.dump({"modele": f"{INFO['nom']} version {INFO['version']}",
           "cas": {"pic": {"horodatage": str(ligne["datetime"].iloc[0]), "reel_kw": float(ligne["conso"].iloc[0]),
                           "prevision_kw": round(prevision, 1), "hier_kw": round(hier, 1),
                           "contributions_kw": contrib.round(1).to_dict()}},
           "global": {"n_lignes": P["n_global"], "importance_kw": imp.round(1).to_dict(), "part": part.round(3).to_dict()}},
          open("reports/shap.json", "w"), indent=2, ensure_ascii=False)
print("\nimages : reports/shap_pic.png, reports/shap_global.png, reports/shap_semaine.png")
