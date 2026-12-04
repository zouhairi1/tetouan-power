"""Calcul d'une journee de prevision : modele, total de la ville, correction en cours de journee, marges."""
import numpy as np
import pandas as pd

from src.variables import FEATURES, JOURS_REQUIS, PAR_JOUR, ZONES, construire, en_kw

DERNIERE_HEURE = 6                                       # mesures utilisees pour corriger la suite de la journee


class HistoriqueInsuffisant(Exception):
    pass


def calculer(modele, info, mesures, ecart_hier=0.0, jour_ferie=False, connues=0):
    """Renvoie un tableau par zone et pour la ville : reel, prevision (faite a minuit), actuelle (corrigee), marge, en kW.

    connues : nombre de mesures de la journee deja recues a l'heure actuelle (0 = prevision de minuit).
    """
    passe = JOURS_REQUIS * PAR_JOUR
    if mesures.iloc[:passe][ZONES].isna().any().any():
        raise HistoriqueInsuffisant
    m = mesures.copy()
    m.loc[passe - PAR_JOUR:passe - 1, ZONES] *= 1 + ecart_hier / 100     # scenario : et si hier avait ete plus haut ?
    X = construire(m)
    X = X[X["datetime"] >= m["datetime"].iloc[passe]].reset_index(drop=True)
    if jour_ferie:                                                       # un jour ferie se comporte comme un dimanche
        X["dayofweek"], X["is_weekend"] = 6, 1
    X["prevision"] = en_kw(X, modele.predict(X[FEATURES]))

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
    return tables


def corriger(t, connues, part):
    """Ajoute a la suite de la journee l'erreur de la derniere heure, qui s'attenue avec le temps."""
    n = min(connues, int(t["reel"].notna().cumprod().sum()))             # mesures sans trou depuis minuit
    p = t["prevision"].to_numpy().copy()
    if n >= DERNIERE_HEURE:
        erreur = (t["reel"] - t["prevision"]).iloc[n - DERNIERE_HEURE:n].mean()
        p[n:] += erreur * part ** np.arange(PAR_JOUR - n)
    return p
