"""Calendrier marocain : jours feries et Ramadan, connus a l'avance (publies chaque annee).

Les fetes religieuses suivent le calendrier lunaire : la date officielle au Maroc peut differer
d'un jour de celle des pays voisins. Les dates ci-dessous sont celles retenues au Maroc.
2017 et 2022 a 2024 : debut et fin du Ramadan verifies dans les donnees (la consommation de 3 h a
4 h 30, repas avant l'aube, monte le premier jour et retombe apres l'Aid).
2025 a 2027 : dates prevues, a confirmer chaque annee avec le calendrier officiel (environ 10 minutes).
Annee absente du tableau : seuls les feries a date fixe sont connus, et un avertissement est ecrit.
"""
import logging
from datetime import date, timedelta

import pandas as pd

FIXES = ["01-01", "01-11", "05-01", "07-30", "08-14", "08-20", "08-21", "11-06", "11-18"]
RELIGIEUX = {                                            # Aid al-Fitr (2 j), Aid al-Adha (2 j), 1er Moharram, Mawlid (2 j)
    2017: ["06-26", "06-27", "09-01", "09-02", "09-22", "12-01", "12-02"],
    2022: ["05-03", "05-04", "07-10", "07-11", "07-30", "10-09", "10-10"],
    2023: ["04-22", "04-23", "06-29", "06-30", "07-19", "09-28", "09-29"],
    2024: ["01-14", "04-10", "04-11", "06-17", "06-18", "07-07", "09-16", "09-17"],   # 14 janvier : Nouvel An amazigh, ferie depuis 2024
    2025: ["01-14", "03-31", "04-01", "06-07", "06-08", "06-27", "09-05", "09-06"],
    2026: ["01-14", "03-21", "03-22", "05-27", "05-28", "06-17", "08-26", "08-27"],
    2027: ["01-14", "03-10", "03-11", "05-17", "05-18", "06-07", "08-16", "08-17"],
}
RAMADAN = {2017: ("05-27", "06-25"), 2022: ("04-03", "05-02"), 2023: ("03-23", "04-21"), 2024: ("03-12", "04-09"),
           2025: ("03-02", "03-30"), 2026: ("02-19", "03-20"), 2027: ("02-08", "03-09")}
VARIABLES = ["ferie", "veille_ferie", "ramadan", "veille_ramadan"]
journal = logging.getLogger("calendrier")


def _jour(annee, mm_jj):
    return date.fromisoformat(f"{annee}-{mm_jj}")


FERIES = {_jour(a, j) for a, r in RELIGIEUX.items() for j in FIXES + r}
JOURS_RAMADAN = {_jour(a, debut) + timedelta(k) for a, (debut, fin) in RAMADAN.items()
                 for k in range((_jour(a, fin) - _jour(a, debut)).days + 1)}


def est_ferie(j):
    return j in FERIES or (j.year not in RELIGIEUX and f"{j:%m-%d}" in FIXES)


def variables_calendrier(dates):
    """dates : Series de datetime. Renvoie ferie, veille_ferie, ramadan, veille_ramadan (0 ou 1)."""
    jours = pd.to_datetime(dates).dt.date
    inconnues = sorted({j.year for j in jours.unique()} - set(RELIGIEUX))
    if inconnues:
        journal.warning("calendrier religieux inconnu pour %s : ajouter les dates dans src/calendrier.py", inconnues)
    uniques = pd.Series(jours.unique(), index=jours.unique())
    table = pd.DataFrame({
        "ferie": uniques.map(est_ferie),
        "veille_ferie": uniques.map(lambda j: est_ferie(j - timedelta(1))),          # hier etait ferie : copier hier se trompe
        "ramadan": uniques.map(lambda j: j in JOURS_RAMADAN),
        "veille_ramadan": uniques.map(lambda j: j - timedelta(1) in JOURS_RAMADAN),  # premier jour (ou lendemain) du Ramadan
    }, index=uniques).astype(int)
    return table.reindex(jours).set_axis(dates.index)
