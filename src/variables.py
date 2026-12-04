"""Variables du modele : le MEME code sert a l'entrainement (src/) et au service (api/).

Le modele prevoit, pour chaque instant de la journee, l'ecart avec la veille a la meme heure, en
proportion de la consommation habituelle. Tout est connu a minuit, avant la journee a prevoir.
Les proportions rendent le modele independant de la taille du reseau : une zone qui grandit, ou un
autre reseau, garde la meme echelle.
"""
import numpy as np
import pandas as pd

ZONES = ["zone1", "zone2", "zone3"]
PAR_JOUR = 144                                           # une mesure toutes les 10 minutes
JOURS_REQUIS = 7                                         # jours de mesures necessaires avant la journee prevue
CALENDRIER = ["hour", "hour_sin", "hour_cos", "dayofweek", "is_weekend"]
PASSE = ["r_2j", "r_7j", "r_moy7", "d_niveau", "d_minuit"]
FEATURES = ["zone"] + CALENDRIER + PASSE


def ajouter_temps(df):
    heure = df["datetime"].dt.hour + df["datetime"].dt.minute / 60   # 13:30 -> 13.5
    df["hour"] = heure
    df["hour_sin"] = np.sin(2 * np.pi * heure / 24)                  # 23 h et 0 h sont voisines
    df["hour_cos"] = np.cos(2 * np.pi * heure / 24)
    df["dayofweek"] = df["datetime"].dt.dayofweek                    # 0 = lundi
    df["is_weekend"] = (df["dayofweek"] >= 5).astype(int)
    return df


def construire(mesures):
    """mesures : datetime (pas de 10 min, jours complets) + zone1, zone2, zone3, vides pour la journee a prevoir.

    Renvoie une ligne par instant et par zone, avec FEATURES, 'hier' et 'niveau' (kW) et 'conso' (kW).
    """
    base = ajouter_temps(mesures[["datetime"]].copy())
    jour = base["datetime"].dt.normalize()
    parties = []
    for numero, zone in enumerate(ZONES, start=1):
        y, d = mesures[zone], base.copy()
        decale = {k: y.shift(k * PAR_JOUR) for k in range(1, 8)}     # meme heure, k jours avant
        moyenne, derniere = y.groupby(jour).mean(), y.groupby(jour).last()
        d["zone"], d["conso"], d["hier"] = numero, y, decale[1]
        d["niveau"] = jour.map(sum(moyenne.shift(k) for k in range(1, 8)) / 7)   # moyenne des 7 derniers jours
        ecarts = {
            "r_2j": decale[2] - decale[1],                           # avant-hier par rapport a hier
            "r_7j": decale[7] - decale[1],                           # meme jour de la semaine derniere
            "r_moy7": sum(decale.values()) / 7 - decale[1],          # moyenne de la semaine
            "d_niveau": jour.map(moyenne.shift(1) - moyenne.shift(2)),   # hier a-t-il depasse avant-hier ?
            "d_minuit": jour.map(derniere.shift(1) - derniere.shift(2)),
        }
        for nom, valeur in ecarts.items():
            d[nom] = valeur / d["niveau"]
        parties.append(d)
    return pd.concat(parties, ignore_index=True)


def en_kw(df, ecart):
    """Transforme la sortie du modele (ecart relatif a la veille) en consommation."""
    return df["hier"].to_numpy() + np.asarray(ecart) * df["niveau"].to_numpy()
