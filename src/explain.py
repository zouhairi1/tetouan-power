"""Explications SHAP du modele en production (TP 8) : pourquoi le modele prevoit-il cette consommation ?

- local  : deux cas reels de la periode de test (le pic de consommation et le creux), avec la
           contribution de chaque variable et la verification d'efficacite (base + somme = prevision) ;
- global : importance moyenne des variables sur un echantillon de la periode de test ;
- dependance : effet de la temperature selon l'heure.
Les 3 codages de l'heure (hour, hour_sin, hour_cos) sont additionnes en une seule variable "heure"
dans les tableaux, pour une lecture simple.
Sorties : reports/shap_pic.png, reports/shap_global.png, reports/shap_temperature.png, reports/shap.json
Lancer depuis le dossier tetouan-power : python src/explain.py
"""
import json
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import yaml

P = yaml.safe_load(open("params.yaml"))["explain"]
INFO = json.load(open("models/model_info.json"))
VARS = INFO["variables"]
CIBLE = yaml.safe_load(open("params.yaml"))["prepare"]["target"]
HEURE = ["hour", "hour_sin", "hour_cos"]

modele = joblib.load("models/model.pkl")
test = pd.read_csv("data/prepared/test.csv", parse_dates=["datetime"])
explainer = shap.TreeExplainer(modele)                   # exact pour les arbres


def regrouper(valeurs):
    """Contributions par variable, les 3 codages de l'heure additionnes."""
    s = pd.Series(valeurs, index=VARS)
    return pd.concat([s.drop(HEURE), pd.Series({"heure": s[HEURE].sum()})])


# --- 1. explications locales : le pic et le creux de la periode de test ---
resultats = {"modele": f"{INFO['nom']} version {INFO['version']}", "cas": {}}
for nom, idx in [("pic", test[CIBLE].idxmax()), ("creux", test[CIBLE].idxmin())]:
    ligne = test.loc[[idx]]
    e = explainer(ligne[VARS])[0]
    contrib = regrouper(e.values).sort_values(key=abs, ascending=False)
    prevision = float(modele.predict(ligne[VARS])[0])
    print(f"--- {nom} : {ligne['datetime'].iloc[0]}  ({ligne['temperature'].iloc[0]:.1f} C, "
          f"reel {ligne[CIBLE].iloc[0]:.0f} kW)")
    print(f"moyenne du modele   : {e.base_values:9.0f} kW")
    for var, c in contrib.items():
        print(f"   {var:22s} {c:+9.0f} kW")
    print(f"base + contributions : {e.base_values + e.values.sum():9.0f} kW = prevision {prevision:.0f} kW")
    resultats["cas"][nom] = {"horodatage": str(ligne["datetime"].iloc[0]),
                             "temperature": float(ligne["temperature"].iloc[0]),
                             "reel_kw": float(ligne[CIBLE].iloc[0]), "prevision_kw": round(prevision, 1),
                             "base_kw": round(float(e.base_values), 1),
                             "contributions_kw": contrib.round(1).to_dict()}
    if nom == "pic":
        shap.plots.waterfall(e, show=False)
        plt.title(f"Pourquoi {prevision:.0f} kW le {ligne['datetime'].iloc[0]:%d/%m %H:%M} ?")
        plt.tight_layout(); plt.savefig("reports/shap_pic.png", dpi=110); plt.close("all")

# --- 2. explication globale : echantillon de la periode de test ---
echantillon = test.sample(P["n_global"], random_state=P["seed"])
debut = time.perf_counter()
sv = explainer(echantillon[VARS])
print(f"\n--- importance globale ({P['n_global']} lignes de test, {time.perf_counter() - debut:.0f} s)")
imp = regrouper(np.abs(sv.values).mean(0)).sort_values(ascending=False)
part = imp / imp.sum()
for var, v in imp.items():
    print(f"   {var:22s} {v:7.0f} kW  ({part[var]:.0%})")
resultats["global"] = {"n_lignes": P["n_global"], "importance_kw": imp.round(1).to_dict(),
                       "part": part.round(3).to_dict()}
shap.plots.beeswarm(sv, show=False)
plt.title("Effet de chaque variable sur la prevision (SHAP, kW)")
plt.tight_layout(); plt.savefig("reports/shap_global.png", dpi=110); plt.close("all")

# --- 3. dependance : effet de la temperature, colore par l'heure ---
fig, ax = plt.subplots(figsize=(7, 4.5))
pts = ax.scatter(echantillon["temperature"], sv[:, "temperature"].values, c=echantillon["hour"],
                 cmap="twilight", s=25)
ax.axhline(0, color="grey", lw=0.8)
ax.set_xlabel("temperature (C)"); ax.set_ylabel("contribution SHAP de la temperature (kW)")
fig.colorbar(pts, label="heure de la journee")
fig.tight_layout(); fig.savefig("reports/shap_temperature.png", dpi=110); plt.close(fig)

json.dump(resultats, open("reports/shap.json", "w"), indent=2, ensure_ascii=False)
print("\nimages : reports/shap_pic.png, reports/shap_global.png, reports/shap_temperature.png")
