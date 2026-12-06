"""Calcul d'une journee de prevision : modele, total de la ville, correction en cours de journee, marges.

Version 3 : le calendrier marocain est une variable du modele (un jour ferie n'est plus traite comme un
dimanche) ; si les mesures d'hier manquent, le modele de secours prevoit a partir d'avant-hier.
"""
import numpy as np
import pandas as pd

from src.variables import FEATURES, FEATURES_SECOURS, JOURS_REQUIS, PAR_JOUR, ZONES, construire, en_kw

DERNIERE_HEURE = 6                                       # mesures utilisees pour corriger la suite de la journee
JOURS_LUS = JOURS_REQUIS + 1                             # 8 jours : 7 pour le modele, un de plus pour le secours


class HistoriqueInsuffisant(Exception):
    pass


def choisir(mesures):
    """'normal' si les 7 derniers jours sont complets, 'secours' si seule la veille manque, sinon erreur."""
    jours = mesures.iloc[:JOURS_LUS * PAR_JOUR][ZONES].isna().any(axis=1).to_numpy().reshape(JOURS_LUS, PAR_JOUR).any(1)
    if not jours[1:].any():
        return "normal"
    if not jours[:-1].any():
        return "secours"
    raise HistoriqueInsuffisant


def calculer(modeles, info, mesures, ecart_hier=0.0, jour_ferie=False, connues=0):
    """modeles : {'normal': ..., 'secours': ...}. mesures : 8 jours, puis la journee a prevoir.

    Renvoie (tables, mode). Un tableau par zone et pour la ville : reel, prevision (faite a minuit),
    actuelle (corrigee), marge, en kW. connues : mesures de la journee deja recues (0 = prevision de minuit).
    """
    mode = choisir(mesures)
    passe = JOURS_LUS * PAR_JOUR
    horizon = 1 if mode == "normal" else 2
    m = mesures.copy()
    dernier = passe - horizon * PAR_JOUR                                 # debut du dernier jour connu
    m.loc[dernier:dernier + PAR_JOUR - 1, ZONES] *= 1 + ecart_hier / 100  # scenario : et si ce jour avait ete plus haut ?
    X = construire(m, horizon)
    X = X[X["datetime"] >= m["datetime"].iloc[passe]].reset_index(drop=True)
    if jour_ferie:                                                       # scenario : la journee est feriee
        X["ferie"] = 1
    variables = FEATURES if mode == "normal" else FEATURES_SECOURS
    X["prevision"] = en_kw(X, modeles[mode].predict(X[variables]))

    tables = {}
    for numero, zone in enumerate(ZONES, start=1):
        x = X[X["zone"] == numero]
        t = pd.DataFrame({"reel": mesures[zone].iloc[passe:].to_numpy(), "prevision": x["prevision"].to_numpy(),
                          "niveau": x["niveau"].to_numpy()})
        t["actuelle"] = corriger(t, connues, info["correction"])
        tables[zone] = t
    tables = {"ville": sum(tables.values()), **tables}
    heures = np.arange(PAR_JOUR) // 6
    for zone, t in tables.items():
        t["marge"] = np.array(info["marges"][zone])[heures] * t["niveau"]
    return tables, mode


def corriger(t, connues, part):
    """Ajoute a la suite de la journee l'erreur de la derniere heure, qui s'attenue avec le temps."""
    n = min(connues, int(t["reel"].notna().cumprod().sum()))             # mesures sans trou depuis minuit
    p = t["prevision"].to_numpy().copy()
    if n >= DERNIERE_HEURE:
        erreur = (t["reel"] - t["prevision"]).iloc[n - DERNIERE_HEURE:n].mean()
        p[n:] += erreur * part ** np.arange(PAR_JOUR - n)
    return p
