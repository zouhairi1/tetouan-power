"""Detection de derive des donnees avec Evidently : compare une periode a l'entrainement.

Reference : donnees d'entrainement (janvier-mai). Periode surveillee : "test" (juin) ou "prod"
(juillet-aout, par defaut). On surveille la consommation vue par le modele : le calendrier (heure,
jour) a toujours la meme distribution.
Sorties : monitoring/drift_<periode>.html (rapport visuel) et reports/drift_<periode>.json.
Lancer depuis le dossier tetouan-power : python monitoring/drift.py prod
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml
from evidently import Report
from evidently.presets import DataDriftPreset

periode = sys.argv[1] if len(sys.argv) > 1 else "prod"
P = yaml.safe_load(open("params.yaml", encoding="utf-8"))["monitoring"]
cols = P["columns"]

train = pd.read_csv("data/prepared/train.csv")
reference = train[train["reseau"] == "tetouan"][cols]      # version 3 : on surveille Tetouan, pas les autres villes apprises
courant = pd.read_csv(f"data/prepared/{periode}.csv")[cols]

rapport = Report([DataDriftPreset(drift_share=P["drift_share"])])
resultat = rapport.run(courant, reference)
Path("monitoring").mkdir(exist_ok=True)
resultat.save_html(f"monitoring/drift_{periode}.html")


def derive_colonne(m):
    """Une colonne derive si son score depasse le seuil (distance) ou passe sous le seuil (p-value)."""
    methode, seuil, score = m["config"]["method"], m["config"]["threshold"], float(m["value"])
    p_value = "p_value" in methode.lower() or "test" in methode.lower()
    return (score < seuil) if p_value else (score >= seuil)


colonnes = {}
for m in resultat.dict()["metrics"]:
    if m["config"]["type"].endswith("ValueDrift"):
        colonnes[m["config"]["column"]] = {
            "methode": m["config"]["method"], "seuil": m["config"]["threshold"],
            "score": round(float(m["value"]), 4), "derive": derive_colonne(m)}
nb = sum(c["derive"] for c in colonnes.values())
part = nb / len(colonnes)
derive = part >= P["drift_share"]

fin_train = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]["train_end"]
print(f"reference : entrainement (jusqu'au {fin_train} exclu), {len(reference)} lignes")
print(f"surveille : {periode}, {len(courant)} lignes\n")
print(f"{'variable':22s} {'moy. ref':>9s} {'moy. ' + periode:>9s} {'score':>8s} {'seuil':>6s}  derive")
for col, c in colonnes.items():
    print(f"{col:22s} {reference[col].mean():9.3f} {courant[col].mean():9.3f} {c['score']:8.3f} "
          f"{c['seuil']:6.2f}  {'OUI' if c['derive'] else 'non'}")
print(f"\nmethode : {next(iter(colonnes.values()))['methode']}")
print(f"{nb}/{len(colonnes)} variables en derive ({part:.0%}) -> "
      f"{'DERIVE DETECTEE : reentrainement conseille' if derive else 'pas de derive'}")
print(f"rapport : monitoring/drift_{periode}.html")

# image PNG ecrite directement dans le depot : distributions reference vs periode surveillee
fig, axes = plt.subplots(1, len(cols), figsize=(4 * len(cols), 3.6))
for ax, col in zip(axes, cols):
    c = colonnes[col]
    ax.hist(reference[col], bins=50, density=True, alpha=0.55, label=f"entrainement (< {fin_train})")
    ax.hist(courant[col], bins=50, density=True, alpha=0.55, label=f"{periode}")
    ax.set_title(f"{col}\nscore {c['score']:.2f} -> {'DERIVE' if c['derive'] else 'stable'}",
                 color="crimson" if c["derive"] else "seagreen", fontsize=10)
    ax.set_yticks([])
axes[0].legend(fontsize=8)
fig.suptitle(f"Derive de la consommation : {periode} vs entrainement ({nb}/{len(cols)} variables en derive)")
fig.tight_layout()
fig.savefig(f"reports/drift_{periode}.png", dpi=110)
plt.close(fig)
print(f"image   : reports/drift_{periode}.png")

json.dump({"periode": periode, "derive": derive, "part_derive": round(part, 3),
           "nb_colonnes_derive": nb, "colonnes": colonnes},
          open(f"reports/drift_{periode}.json", "w"), indent=2)
