"""Controles qualite des donnees preparees, avant tout entrainement.

Verifie sur train, test et prod : colonnes attendues, valeurs manquantes, bornes physiques,
pas de temps regulier (10 min), et ordre chronologique entre les trois parties.
Version 3 : train contient aussi d'autres villes (colonne reseau), mesurees en amperes. Les bornes en kW,
le pas de temps et l'ordre chronologique portent sur Tetouan ; les autres villes ont leurs propres controles.
Ecrit reports/validation.json et sort avec le code 1 si un controle echoue
(DVC et Prefect s'arretent alors).
Lancer depuis le dossier tetouan-power : python src/validate.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

from variables import CAL

DOSSIER = Path("data/prepared")
PARTIES = ["train", "test", "prod"]
# bornes plausibles (larges : on cherche les valeurs absurdes)
KW = {"conso": (1000, 100000), "hier": (1000, 100000), "niveau": (1000, 100000)}   # Tetouan, en kW
BORNES = {
    "zone": (1, 3),
    "r_2j": (-1.5, 1.5),                 # ecarts, en proportion de la consommation habituelle
    "r_7j": (-1.5, 1.5),
    "r_moy7": (-1.5, 1.5),
    "d_niveau": (-1, 1),
    "d_minuit": (-1, 1),
    "hour": (0, 24),
    "hour_sin": (-1, 1),
    "hour_cos": (-1, 1),
    "dayofweek": (0, 6),
    "is_weekend": (0, 1),
    **{c: (0, 1) for c in CAL},          # calendrier marocain
}


def controler(nom, df):
    res = []                                         # liste de (controle, ok, detail)
    attendues = ["datetime", "reseau"] + list(KW) + list(BORNES) + ["ecart"]
    manquantes = [c for c in attendues if c not in df.columns]
    res.append(("colonnes attendues", not manquantes, f"manquantes : {manquantes}" if manquantes else "toutes presentes"))
    res.append(("au moins 1 000 lignes", len(df) >= 1000, f"{len(df)} lignes"))
    na = int(df.isna().sum().sum())
    res.append(("aucune valeur manquante", na == 0, f"{na} valeur(s) manquante(s)"))
    tet, autres = df[df["reseau"] == "tetouan"], df[df["reseau"] != "tetouan"]
    for col, (bas, haut) in [*BORNES.items(), *KW.items()]:
        d = tet if col in KW else df
        if col in d:
            hors = int(((d[col] < bas) | (d[col] > haut)).sum())
            res.append((f"{col} dans [{bas}, {haut}]", hors == 0,
                        f"min {d[col].min():.2f}, max {d[col].max():.2f}, {hors} hors bornes"))
    if len(autres):
        negatifs = int((autres[["conso", "hier", "niveau"]] <= 0).sum().sum())
        res.append(("autres villes : consommations positives", negatifs == 0, f"{negatifs} valeur(s) <= 0"))
        taille = autres.groupby(["reseau", autres["datetime"].dt.date]).size()      # chaque zone : 144 mesures par jour
        partiels = int((taille % 144 != 0).sum())
        res.append(("autres villes : journees completes", partiels == 0, f"{partiels} journee(s) incomplete(s)"))
    pas = tet.groupby("zone")["datetime"].diff().dropna()
    irreg = int((pas != pd.Timedelta(minutes=10)).sum())
    res.append(("pas de temps regulier (10 min)", irreg == 0, f"{irreg} ecart(s) irregulier(s)"))
    return [{"partie": nom, "controle": c, "ok": bool(ok), "detail": d} for c, ok, d in res]


def main():
    donnees = {p: pd.read_csv(DOSSIER / f"{p}.csv", parse_dates=["datetime"]) for p in PARTIES}
    resultats = []
    for nom, df in donnees.items():
        resultats += controler(nom, df)
    # les trois parties se suivent sans se chevaucher (pas de fuite du futur vers le passe)
    tet = {p: d[d["reseau"] == "tetouan"] for p, d in donnees.items()}
    ordre = all(tet[a]["datetime"].max() < tet[b]["datetime"].min()
                for a, b in zip(PARTIES, PARTIES[1:]))
    resultats.append({"partie": "toutes", "controle": "ordre chronologique train < test < prod (Tetouan)",
                      "ok": ordre, "detail": "sans chevauchement" if ordre else "chevauchement !"})

    for r in resultats:
        print(f"{'OK   ' if r['ok'] else 'ECHEC'} {r['partie']:6s} {r['controle']:38s} {r['detail']}")
    echecs = [r for r in resultats if not r["ok"]]
    Path("reports").mkdir(exist_ok=True)
    json.dump({"valide": not echecs, "nb_controles": len(resultats), "nb_echecs": len(echecs),
               "resultats": resultats}, open("reports/validation.json", "w"), indent=2)
    print(f"\n{len(resultats)} controles, {len(echecs)} echec(s) -> "
          f"{'DONNEES VALIDES' if not echecs else 'DONNEES REFUSEES'}")
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    main()
