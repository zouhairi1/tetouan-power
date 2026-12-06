"""Trois tests pour verifier que le modele en service est bon, sur des donnees qu'il n'a jamais vues.

Le modele teste est celui de l'API (models/model.pkl). Il est compare a la methode la plus simple :
copier la consommation de la veille a la meme heure. Les regles de reussite ont ete fixees AVANT
de lancer les tests.

  Test 1 - Tetouan, septembre a decembre 2017 (mois jamais utilises par le projet)
           reussi si le modele fait mieux que copier la veille dans au moins 2 zones sur 3.
  Test 2 - Le pic de chaque journee (heure et niveau), memes mois
           reussi si le niveau du pic est plus juste que copier la veille dans au moins 2 zones sur 3.
  Test 3 - Trois autres villes du Maroc, 2022 a 2024 (15 zones, donnees recentes et reelles)
           reussi si le modele fait mieux que copier la veille dans au moins la moitie des zones.
           Version 3 : Laayoune et Boujdour servent a l'entrainement jusqu'a aout 2023 ; elles ne sont donc
           testees qu'a partir de septembre 2023. Foum El Oued, jamais vue, est testee sur toute la periode.
Le test 1 dit aussi quelle part des mesures tombe dans la marge affichee (prevue : 90 %).

Lancer depuis le dossier tetouan-power :
  python src/verifier_modele.py          les trois tests
  python src/verifier_modele.py 3        un seul test
Pour chaque zone, trois chiffres disent si le resultat peut etre du au hasard (calcul jour par jour) :
  jours gagnes   part des journees ou le modele se trompe moins que copier la veille
  hasard         probabilite de gagner autant de journees si les deux methodes etaient egales (test du signe)
  intervalle     gain moyen du modele, en points d'erreur, avec 95 % de confiance ; on tire 2 000 fois
                 des semaines entieres au hasard (bootstrap), car deux jours qui se suivent se ressemblent
Sorties : reports/verification.json et reports/verif_1_mois.png, verif_2_pic.png, verif_3_villes.png
"""
import json
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import binomtest

import yaml

from prepare import RAW, charger, lire_ville, nettoyer
from variables import FEATURES, JOURS_REQUIS, PAR_JOUR, ZONES, construire, en_kw

DEBUT_CONTROLE = "2017-09-01"                            # le modele en service a appris avant juillet 2017
VILLES = {"Laâyoune": "laayoune", "Boujdour": "boujdour", "Foum El Oued": "foum_eloued"}
VERT, ENCRE = "#00855f", "#50665e"
modele = joblib.load("models/model.pkl")
INFO = json.load(open("models/model_info.json"))
PREPARE = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]
resultats = {}


def prevoir(mesures):
    """mesures : datetime + zone1, zone2, zone3. Renvoie une ligne par instant et par zone, avec les deux previsions."""
    X = construire(mesures)
    X = X.dropna(subset=FEATURES + ["conso", "hier", "niveau"]).reset_index(drop=True)
    X["modele"] = en_kw(X, modele.predict(X[FEATURES]))
    X["veille"] = X["hier"]                                # copier la veille a la meme heure
    X["jour"] = X["datetime"].dt.normalize()
    return X


def erreur(df, colonne):
    """Erreur moyenne en % de la consommation reelle."""
    return float((np.abs(df[colonne] - df["conso"]) / df["conso"]).mean() * 100)


def par_jour(df, colonne):
    """Erreur moyenne de chaque journee, en %."""
    return (np.abs(df[colonne] - df["conso"]) / df["conso"]).groupby(df["jour"]).mean() * 100


def confiance(err_modele, err_veille, tirages=2000):
    """err_* : erreur de chaque journee (index = jour). Le gain est positif quand le modele se trompe moins."""
    gain = (err_veille - err_modele).dropna()
    gagnes = int((gain > 0).sum())
    semaines = gain.groupby(gain.index.to_period("W")).agg(["sum", "size"])
    rng = np.random.default_rng(42)
    tirage = rng.integers(0, len(semaines), size=(tirages, len(semaines)))
    moyennes = semaines["sum"].to_numpy()[tirage].sum(1) / semaines["size"].to_numpy()[tirage].sum(1)
    bas, haut = np.percentile(moyennes, [2.5, 97.5])
    return {"jours": int(len(gain)), "jours_gagnes_pct": round(100 * gagnes / len(gain), 1),
            "hasard_p": float(binomtest(gagnes, len(gain), 0.5, alternative="greater").pvalue),
            "gain_points": round(float(gain.mean()), 2), "intervalle_95": [round(float(bas), 2), round(float(haut), 2)]}


def texte_confiance(c):
    p = c["hasard_p"]
    hasard = "moins de 1 sur 1000" if p < 0.001 else f"{p * 100:.1f} %".replace(".", ",")
    bas, haut = (f"{v:+.2f}".replace(".", ",") for v in c["intervalle_95"])
    return (f"jours gagnés {c['jours_gagnes_pct']:.0f} % | hasard : {hasard} | "
            f"gain {c['gain_points']:+.2f} point(s), à 95 % entre {bas} et {haut}".replace(".", ","))


def graphique(fichier, titre, noms, modele_pct, veille_pct, unite="%"):
    """Barres groupees : une couleur par methode, la valeur au bout de chaque barre."""
    y = np.arange(len(noms))
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(noms) + 2.0))
    for decalage, valeurs, couleur, nom in ((-0.2, modele_pct, VERT, "Notre modèle"),
                                            (0.2, veille_pct, ENCRE, "Copier la veille")):
        barres = ax.barh(y + decalage, valeurs, height=0.38, color=couleur, label=nom)
        ax.bar_label(barres, labels=[f"{v:.1f} {unite}".replace(".", ",") for v in valeurs], padding=4, fontsize=9)
    ax.set_yticks(y, noms)
    ax.invert_yaxis()
    ax.set_xlabel(f"erreur moyenne ({unite}) : plus petit = meilleur")
    ax.set_xlim(0, max(max(modele_pct), max(veille_pct)) * 1.18)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=2, frameon=False, borderaxespad=0.2)
    ax.set_title(titre, loc="left", fontsize=11, pad=26)
    fig.tight_layout()
    fig.savefig(fichier, dpi=110)
    plt.close(fig)


def verdict(nom, gagnees, total, minimum):
    ok = gagnees >= minimum
    print(f"\n=> {nom} : le modèle gagne dans {gagnees} zone(s) sur {total} (il en faut {minimum}) : "
          f"{'RÉUSSI' if ok else 'ÉCHEC'}")
    return ok


def controle_tetouan():
    return prevoir(nettoyer(charger(RAW))[["datetime", *ZONES]])


# --- Test 1 ------------------------------------------------------------------
def test_1(X):
    print("\nTEST 1 - Tétouan, septembre à décembre 2017 : erreur moyenne de chaque prévision")
    X = X[X["datetime"] >= DEBUT_CONTROLE]
    lignes = []
    for numero in (1, 2, 3):
        z = X[X["zone"] == numero]
        marge = z["datetime"].dt.hour.map(lambda h: INFO["marges"][ZONES[numero - 1]][h]) * z["niveau"]
        lignes.append({"zone": f"Zone {numero}", "modele": erreur(z, "modele"), "veille": erreur(z, "veille"),
                       "dans_la_marge": float(((z["modele"] - z["conso"]).abs() <= marge).mean() * 100),
                       "confiance": confiance(par_jour(z, "modele"), par_jour(z, "veille"))})
    for l in lignes:
        print(f"   {l['zone']} : modèle {l['modele']:4.1f} %   copier la veille {l['veille']:4.1f} %   "
              f"{'mieux' if l['modele'] < l['veille'] else 'PAS MIEUX'}   dans la marge à 90 % : {l['dans_la_marge']:.0f} %"
              f"\n      {texte_confiance(l['confiance'])}")
    graphique("reports/verif_1_mois.png", "Test 1 – Tétouan, septembre à décembre 2017",
              [l["zone"] for l in lignes], [l["modele"] for l in lignes], [l["veille"] for l in lignes])
    gagnees = sum(l["modele"] < l["veille"] for l in lignes)
    return {"zones": lignes, "reussi": verdict("Test 1", gagnees, 3, 2)}


# --- Test 2 ------------------------------------------------------------------
def test_2(X):
    print("\nTEST 2 - Le pic de chaque journée, septembre à décembre 2017")
    X = X[X["datetime"] >= DEBUT_CONTROLE]
    complets = X.groupby(["zone", "jour"])["conso"].transform("size") == PAR_JOUR      # journees entieres seulement
    lignes = []
    for numero in (1, 2, 3):
        z = X[complets & (X["zone"] == numero)]
        jours = z.groupby("jour")
        reel = jours["conso"].max()
        heure_reelle = jours.apply(lambda j: j["datetime"].iloc[j["conso"].argmax()], include_groups=False)
        res = {"zone": f"Zone {numero}", "jours": int(len(reel))}
        erreurs = {}
        for methode in ("modele", "veille"):
            prevu = jours[methode].max()
            heure = jours.apply(lambda j: j["datetime"].iloc[j[methode].argmax()], include_groups=False)
            ecart_min = (heure - heure_reelle).abs().dt.total_seconds() / 60
            erreurs[methode] = np.abs(prevu - reel) / reel * 100
            res[methode] = float(erreurs[methode].mean())                             # niveau du pic
            res[f"{methode}_heure_1h"] = float((ecart_min <= 60).mean() * 100)        # heure du pic a 1 h pres
        res["confiance"] = confiance(erreurs["modele"], erreurs["veille"])
        lignes.append(res)
    for l in lignes:
        print(f"   {l['zone']} ({l['jours']} jours) : niveau du pic, erreur modèle {l['modele']:4.1f} %, "
              f"copier la veille {l['veille']:4.1f} % | heure du pic à 1 h près : modèle {l['modele_heure_1h']:3.0f} % "
              f"des jours, copier la veille {l['veille_heure_1h']:3.0f} %\n      {texte_confiance(l['confiance'])}")
    graphique("reports/verif_2_pic.png", "Test 2 – Niveau du pic de chaque journée, septembre à décembre 2017",
              [l["zone"] for l in lignes], [l["modele"] for l in lignes], [l["veille"] for l in lignes])
    gagnees = sum(l["modele"] < l["veille"] for l in lignes)
    return {"zones": lignes, "reussi": verdict("Test 2", gagnees, 3, 2)}


# --- Test 3 ------------------------------------------------------------------
def test_3():
    print("\nTEST 3 - Trois autres villes du Maroc, septembre 2022 à mai 2024 (Foum El Oued jamais vue ; Laâyoune et Boujdour apprises jusqu'à août 2023)")
    lignes = []
    for ville, fichier in VILLES.items():
        d = lire_ville(f"data/autres_villes/{fichier}.csv")
        appris = fichier in PREPARE.get("autres_villes", [])
        for colonne in d.columns:
            # chaque zone passe par le modele comme une zone 1 de Tetouan (regle fixee avant le test)
            serie = d[colonne]
            X = prevoir(pd.DataFrame({"datetime": d.index, **{z: serie.to_numpy() for z in ZONES}}))
            X = X[X["zone"] == 1]
            if appris:                                   # mois deja vus a l'entrainement : exclus
                X = X[X["datetime"] >= PREPARE["fin_autres_villes"]]
            lignes.append({"zone": f"{ville} {colonne.replace('zone', 'zone ')}" + (" *" if appris else ""),
                           "jours": int(X["jour"].nunique()),
                           "modele": erreur(X, "modele"), "veille": erreur(X, "veille"),
                           "confiance": confiance(par_jour(X, "modele"), par_jour(X, "veille"))})
    for l in lignes:
        print(f"   {l['zone']:22s} ({l['jours']:3d} jours) : modèle {l['modele']:5.1f} %   copier la veille "
              f"{l['veille']:5.1f} %   {'mieux' if l['modele'] < l['veille'] else 'PAS MIEUX'}\n      {texte_confiance(l['confiance'])}")
    print("   * ville apprise jusqu'à août 2023 : testée de septembre 2023 à mai 2024 seulement")
    graphique("reports/verif_3_villes.png", "Test 3 – Autres villes du Maroc, 2022 à 2024 (* : depuis septembre 2023)",
              [l["zone"] for l in lignes], [l["modele"] for l in lignes], [l["veille"] for l in lignes])
    gagnees = sum(l["modele"] < l["veille"] for l in lignes)
    return {"zones": lignes, "reussi": verdict("Test 3", gagnees, len(lignes), (len(lignes) + 1) // 2)}


if __name__ == "__main__":
    choisis = sys.argv[1:] or ["1", "2", "3"]
    sortie = Path("reports/verification.json")
    resultats = json.loads(sortie.read_text(encoding="utf-8")) if sortie.exists() else {}
    if {"1", "2"} & set(choisis):
        X = controle_tetouan()
        if "1" in choisis:
            resultats["test_1"] = test_1(X)
        if "2" in choisis:
            resultats["test_2"] = test_2(X)
    if "3" in choisis:
        resultats["test_3"] = test_3()
    sortie.write_text(json.dumps(resultats, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nRÉSUMÉ")
    for nom, r in sorted(resultats.items()):
        print(f"   {nom.replace('_', ' ')} : {'RÉUSSI' if r['reussi'] else 'ÉCHEC'}")
    print("Images : reports/verif_1_mois.png, reports/verif_2_pic.png, reports/verif_3_villes.png")
