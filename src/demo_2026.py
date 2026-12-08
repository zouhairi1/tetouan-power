"""Demonstration avec des dates d'aujourd'hui : fabrique un fichier de mesures de TEST.

ATTENTION : ce ne sont PAS de vraies mesures de 2026. Ce sont les mesures de Tetouan de 2017,
decalees d'un nombre entier de semaines (le jour de la semaine est garde) pour tomber sur les
8 derniers jours jusqu'a maintenant. Elles montrent que l'application accepte n'importe quelle date ;
elles ne disent rien de la precision du modele en 2026.

    python src/demo_2026.py              sauvegarde la base de l'API, puis ecrit le fichier CSV
                                         a importer sur la page « Donnees » du site
    python src/demo_2026.py restaurer    remet la base de demonstration (juillet-aout 2017)
"""
import math
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

BASE = Path("donnees/mesures.db")
SAUVEGARDE = Path("donnees/mesures_2017_sauvegarde.db")
SORTIE = Path("donnees/mesures_TEST_2026_decalees_de_2017.csv")
SOURCE = "data/raw/tetouan_power.csv"
JOURS = 8                                                # 7 jours pour prevoir + 1 pour le modele de secours


def preparer():
    if not BASE.exists():
        sys.exit("donnees/mesures.db absente : demarrer l'API une fois (demarrer.bat), puis relancer.")
    if SAUVEGARDE.exists():                              # ne jamais ecraser la vraie sauvegarde de 2017
        print(f"sauvegarde deja faite : {SAUVEGARDE}")
    else:
        shutil.copy2(BASE, SAUVEGARDE)
        print(f"base de l'API sauvegardee : {SAUVEGARDE}")

    maintenant = pd.Timestamp(datetime.now()).floor("10min")
    aujourdhui = maintenant.date()
    ecart = (aujourdhui - date(2017, aujourdhui.month, aujourdhui.day)).days
    decalage = timedelta(days=math.ceil(ecart / 7) * 7)  # semaines entieres : lundi reste lundi
    debut = pd.Timestamp(aujourdhui - timedelta(JOURS))

    df = pd.read_csv(SOURCE)
    df["datetime"] = pd.to_datetime(df["DateTime"], format="%m/%d/%Y %H:%M") + decalage
    df = df[(df["datetime"] >= debut) & (df["datetime"] <= maintenant)]
    if df.empty or df["datetime"].min() > debut:
        sys.exit("Les mesures de 2017 ne couvrent pas cette periode (debut janvier) : choisir une autre date.")
    df = df.rename(columns={"Zone 1 Power Consumption": "zone1", "Zone 2  Power Consumption": "zone2",
                            "Zone 3  Power Consumption": "zone3"})
    df["datetime"] = df["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    df[["datetime", "zone1", "zone2", "zone3"]].round(2).to_csv(SORTIE, index=False)

    origine = (debut - decalage).date()
    print(f"fichier de TEST ecrit : {SORTIE} ({len(df)} lignes)")
    print(f"  du {debut.date()} au {maintenant:%Y-%m-%d %H:%M} = mesures reelles de Tetouan "
          f"du {origine} au {(maintenant - decalage):%Y-%m-%d %H:%M}, decalees de {decalage.days} jours")
    print("Etape suivante : site -> page « Donnees » -> importer ce fichier. "
          "Apres la demonstration : demo_2026.bat restaurer")


def restaurer():
    if not SAUVEGARDE.exists():
        sys.exit("Aucune sauvegarde : la base n'a pas ete modifiee par ce script.")
    shutil.copy2(SAUVEGARDE, BASE)
    print("base de demonstration remise (juillet-aout 2017) : le site rejoue de nouveau le mois d'aout 2017.")


if __name__ == "__main__":
    restaurer() if sys.argv[1:] == ["restaurer"] else preparer()
