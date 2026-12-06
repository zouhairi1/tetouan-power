"""Calendrier marocain : jours feries et Ramadan, connus a l'avance (publies chaque annee).

Les fetes religieuses suivent le calendrier lunaire : la date officielle au Maroc peut differer
d'un jour de celle des pays voisins. Les dates ci-dessous sont celles retenues au Maroc.
Couvre 2017 (Tetouan) et 2022 a 2024 (autres villes, test 3). Debut et fin du Ramadan verifies dans
les donnees : la consommation de 3 h a 4 h 30 (repas avant l'aube) monte le premier jour et retombe apres l'Aid.
"""
from datetime import date, timedelta

import pandas as pd

FIXES = ["01-01", "01-11", "05-01", "07-30", "08-14", "08-20", "08-21", "11-06", "11-18"]
RELIGIEUX = {                                            # Aid al-Fitr (2 j), Aid al-Adha (2 j), 1er Moharram, Mawlid (2 j)
    2017: ["06-26", "06-27", "09-01", "09-02", "09-22", "12-01", "12-02"],
    2022: ["05-03", "05-04", "07-10", "07-11", "07-30", "10-09", "10-10"],
    2023: ["04-22", "04-23", "06-29", "06-30", "07-19", "09-28", "09-29"],
    2024: ["01-14", "04-10", "04-11", "06-17", "06-18", "07-07", "09-16", "09-17"],   # 14 janvier : Nouvel An amazigh, ferie depuis 2024
}
RAMADAN = {2017: ("05-27", "06-25"), 2022: ("04-03", "05-02"), 2023: ("03-23", "04-21"), 2024: ("03-12", "04-09")}


def _jours(annee, liste):
    return {date.fromisoformat(f"{annee}-{j}") for j in liste}


FERIES = set().union(*(_jours(a, FIXES + r) for a, r in RELIGIEUX.items()))
JOURS_RAMADAN = {date.fromisoformat(f"{a}-{debut}") + timedelta(k)
                 for a, (debut, fin) in RAMADAN.items()
                 for k in range((date.fromisoformat(f"{a}-{fin}") - date.fromisoformat(f"{a}-{debut}")).days + 1)}
ANNEES = set(RELIGIEUX)


def variables_calendrier(dates):
    """dates : Series de datetime. Renvoie ferie, veille_ferie, ramadan, veille_ramadan (0 ou 1)."""
    jour = pd.to_datetime(dates).dt.date
    veille = jour.map(lambda j: j - timedelta(1))
    inconnues = set(jour.map(lambda j: j.year)) - ANNEES
    if inconnues:
        raise ValueError(f"calendrier inconnu pour {sorted(inconnues)} : ajouter les dates dans src/calendrier.py")
    return pd.DataFrame({
        "ferie": jour.isin(FERIES).astype(int),
        "veille_ferie": veille.isin(FERIES).astype(int),          # hier etait ferie : copier hier se trompe
        "ramadan": jour.isin(JOURS_RAMADAN).astype(int),
        "veille_ramadan": veille.isin(JOURS_RAMADAN).astype(int),  # premier jour (ou lendemain) du Ramadan
    }, index=dates.index)
