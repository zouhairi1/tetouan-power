"""Controles qualite des donnees preparees, avant tout entrainement.

Verifie sur train, test et prod : colonnes attendues, valeurs manquantes, bornes physiques,
pas de temps regulier (10 min), et ordre chronologique entre les trois parties.
Ecrit reports/validation.json et sort avec le code 1 si un controle echoue
(DVC et Prefect s'arretent alors).
Lancer depuis le dossier tetouan-power : python src/validate.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

DOSSIER = Path("data/prepared")
PARTIES = ["train", "test", "prod"]
# bornes plausibles (larges : on cherche les valeurs absurdes)
BORNES = {
    "zone": (1, 3),
    "conso": (1000, 100000),             # kW
    "hier": (1000, 100000),
    "niveau": (1000, 100000),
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
}


def controler(nom, df):
    res = []                                         # liste de (controle, ok, detail)
    attendues = ["datetime"] + list(BORNES) + ["ecart"]
    manquantes = [c for c in attendues if c not in df.columns]
    res.append(("colonnes attendues", not manquantes, f"manquantes : {manquantes}" if manquantes else "toutes presentes"))
    res.append(("au moins 1 000 lignes", len(df) >= 1000, f"{len(df)} lignes"))
    na = int(df.isna().sum().sum())
    res.append(("aucune valeur manquante", na == 0, f"{na} valeur(s) manquante(s)"))
    for col, (bas, haut) in BORNES.items():
        if col in df:
            hors = int(((df[col] < bas) | (df[col] > haut)).sum())
            res.append((f"{col} dans [{bas}, {haut}]", hors == 0,
                        f"min {df[col].min():.2f}, max {df[col].max():.2f}, {hors} hors bornes"))
    pas = df.groupby("zone")["datetime"].diff().dropna()
    irreg = int((pas != pd.Timedelta(minutes=10)).sum())
    res.append(("pas de temps regulier (10 min)", irreg == 0, f"{irreg} ecart(s) irregulier(s)"))
    return [{"partie": nom, "controle": c, "ok": bool(ok), "detail": d} for c, ok, d in res]


def main():
    donnees = {p: pd.read_csv(DOSSIER / f"{p}.csv", parse_dates=["datetime"]) for p in PARTIES}
    resultats = []
    for nom, df in donnees.items():
        resultats += controler(nom, df)
    # les trois parties se suivent sans se chevaucher (pas de fuite du futur vers le passe)
    ordre = all(donnees[a]["datetime"].max() < donnees[b]["datetime"].min()
                for a, b in zip(PARTIES, PARTIES[1:]))
    resultats.append({"partie": "toutes", "controle": "ordre chronologique train < test < prod",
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
