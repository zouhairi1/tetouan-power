"""Variables du modele : le MEME code sert a l'entrainement (src/) et au service (api/).

Le modele prevoit, pour chaque instant de la journee, l'ecart avec la veille a la meme heure, en
proportion de la consommation habituelle. Tout est connu a minuit, avant la journee a prevoir.
Les proportions rendent le modele independant de la taille du reseau : une zone qui grandit, ou un
autre reseau, garde la meme echelle.
Version 3 : le calendrier marocain (jours feries, Ramadan) s'ajoute aux variables.
Modele de secours : quand les mesures d'hier manquent, il prevoit a partir d'avant-hier (horizon 2).
"""
import numpy as np
import pandas as pd

try:
    from calendrier import VARIABLES as CAL, variables_calendrier       # scripts de src/
except ImportError:
    from src.calendrier import VARIABLES as CAL, variables_calendrier   # API

ZONES = ["zone1", "zone2", "zone3"]
PAR_JOUR = 144                                           # une mesure toutes les 10 minutes
JOURS_REQUIS = 7                                         # jours de mesures necessaires avant la journee prevue
CALENDRIER = ["hour", "hour_sin", "hour_cos", "dayofweek", "is_weekend"]
PASSE = ["r_2j", "r_7j", "r_moy7", "d_niveau", "d_minuit"]
FEATURES = ["zone"] + CALENDRIER + PASSE + CAL
FEATURES_SECOURS = ["zone"] + CALENDRIER + PASSE         # tel qu'essaye (src/essai_ameliorations.py, D)


def ajouter_temps(df):
    heure = df["datetime"].dt.hour + df["datetime"].dt.minute / 60   # 13:30 -> 13.5
    df["hour"] = heure
    df["hour_sin"] = np.sin(2 * np.pi * heure / 24)                  # 23 h et 0 h sont voisines
    df["hour_cos"] = np.cos(2 * np.pi * heure / 24)
    df["dayofweek"] = df["datetime"].dt.dayofweek                    # 0 = lundi
    df["is_weekend"] = (df["dayofweek"] >= 5).astype(int)
    return df


def construire_serie(dates, y, numero, horizon=1):
    """Une zone : dates sur une grille de 10 minutes (jours complets), y sa consommation.

    horizon : la derniere journee connue est J-horizon (1 : hier ; 2 : avant-hier, modele de secours).
    'hier' est la consommation de cette derniere journee connue, a la meme heure.
    """
    d = ajouter_temps(pd.DataFrame({"datetime": pd.to_datetime(np.asarray(dates))}))
    y = pd.Series(np.asarray(y, dtype=float))
    jour = d["datetime"].dt.normalize()
    h = horizon
    decale = {k: y.shift(k * PAR_JOUR) for k in range(1, h + 7)}     # meme heure, k jours avant
    moyenne, derniere = y.groupby(jour).mean(), y.groupby(jour).last()
    d["zone"], d["conso"], d["hier"] = numero, y, decale[h]
    d["niveau"] = jour.map(sum(moyenne.shift(k) for k in range(h, h + 7)) / 7)   # moyenne des 7 derniers jours connus
    ecarts = {
        "r_2j": decale[h + 1] - decale[h],                           # la veille du dernier jour connu
        "r_7j": decale[7] - decale[h],                               # meme jour de la semaine derniere
        "r_moy7": sum(decale[k] for k in range(h, h + 7)) / 7 - decale[h],   # moyenne de la semaine
        "d_niveau": jour.map(moyenne.shift(h) - moyenne.shift(h + 1)),       # le dernier jour a-t-il depasse le precedent ?
        "d_minuit": jour.map(derniere.shift(h) - derniere.shift(h + 1)),
    }
    for nom, valeur in ecarts.items():
        d[nom] = valeur / d["niveau"]
    return pd.concat([d, variables_calendrier(d["datetime"])], axis=1)


def construire(mesures, horizon=1):
    """mesures : datetime (pas de 10 min, jours complets) + zone1, zone2, zone3, vides pour la journee a prevoir.

    Renvoie une ligne par instant et par zone, avec FEATURES, 'hier' et 'niveau' (kW) et 'conso' (kW).
    """
    return pd.concat([construire_serie(mesures["datetime"], mesures[z], n, horizon)
                      for n, z in enumerate(ZONES, start=1)], ignore_index=True)


def en_kw(df, ecart):
    """Transforme la sortie du modele (ecart relatif a la veille) en consommation."""
    return df["hier"].to_numpy() + np.asarray(ecart) * df["niveau"].to_numpy()
