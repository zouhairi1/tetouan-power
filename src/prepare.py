"""Preparation des donnees Tetouan : nettoyage, variables, decoupage chronologique.

Entrees : data/raw/tetouan_power.csv ; data/autres_villes/ (version 3 : Laayoune et Boujdour, jusqu'a aout 2023)
Sorties : data/prepared/train.csv, test.csv, prod.csv (dates dans params.yaml), une ligne par instant et par zone ;
          les autres villes vont seulement dans train.csv (colonne reseau) ;
          secours_train.csv, secours_test.csv : Tetouan, prevision depuis avant-hier (modele de secours)
Lancer depuis le dossier tetouan-power : python src/prepare.py
"""
from pathlib import Path

import pandas as pd
import yaml


from variables import FEATURES, FEATURES_SECOURS, PASSE, ajouter_temps, construire, construire_serie  # noqa: F401

RAW = Path("data/raw/tetouan_power.csv")
VILLES = Path("data/autres_villes")
COLONNES_SORTIE = ["datetime", "reseau"] + FEATURES + ["hier", "niveau", "conso", "ecart"]
OUT = Path("data/prepared")

# noms d'origine (avec doubles espaces) -> noms courts et sans espace
COLONNES = {
    "DateTime": "datetime",
    "Temperature": "temperature",
    "Humidity": "humidity",
    "Wind Speed": "wind_speed",
    "general diffuse flows": "general_diffuse_flows",
    "diffuse flows": "diffuse_flows",
    "Zone 1 Power Consumption": "zone1",
    "Zone 2  Power Consumption": "zone2",
    "Zone 3  Power Consumption": "zone3",
}


def charger(chemin):
    df = pd.read_csv(chemin)
    df.columns = [" ".join(c.split()) for c in df.columns]      # espaces multiples -> un seul
    df = df.rename(columns={" ".join(k.split()): v for k, v in COLONNES.items()})
    df["datetime"] = pd.to_datetime(df["datetime"], format="%m/%d/%Y %H:%M")
    return df


def nettoyer(df):
    n0 = len(df)
    df = df.drop_duplicates(subset="datetime").sort_values("datetime").reset_index(drop=True)
    df = df.dropna()
    print(f"nettoyage        : {n0} lignes -> {len(df)} (doublons et valeurs manquantes retires)")
    return df


def lire_ville(fichier):
    """Grille reguliere de 10 minutes. Les journees avec une coupure (0) ou un trou de plus d'une heure sont ecartees."""
    d = pd.read_csv(fichier, parse_dates=["datetime"]).drop_duplicates("datetime")    # changements d'heure
    d = d.set_index("datetime").sort_index()
    grille = pd.date_range(d.index[0].normalize() + pd.Timedelta(days=1), d.index[-1].normalize(),
                           freq="10min", inclusive="left")
    d = d.reindex(grille).where(lambda v: v > 0)                                       # 0 = compteur coupe
    d = d.interpolate(limit=5, limit_area="inside")
    incomplets = d.isna().groupby(d.index.normalize()).transform("any")
    return d.mask(incomplets).rename_axis("datetime")


def autres_villes(p):
    """Chaque zone des autres villes passe comme une zone 1 (regle de l'essai B). Unites differentes (amperes) :
    sans importance, le modele n'apprend que des proportions.
    Les journees aux ecarts absurdes (compteur defaillant : un jour 4 fois plus haut que d'habitude) sont retirees,
    avec les memes bornes que src/validate.py."""
    from validate import BORNES
    parties, retires = [], 0
    for ville in p["autres_villes"]:
        d = lire_ville(VILLES / f"{ville}.csv")
        d = d[d.index < p["fin_autres_villes"]]
        for colonne in d.columns:
            x = avec_cible(construire_serie(d.index, d[colonne], 1).assign(reseau=ville))
            hors = pd.concat([(x[c] < BORNES[c][0]) | (x[c] > BORNES[c][1]) for c in PASSE], axis=1).any(axis=1)
            mauvais = x.loc[hors, "datetime"].dt.normalize().unique()
            retires += len(mauvais)
            parties.append(x[~x["datetime"].dt.normalize().isin(mauvais)])
    print(f"autres villes    : {retires} journee(s) aux ecarts absurdes retiree(s) (compteur defaillant)")
    return pd.concat(parties, ignore_index=True)


def avec_cible(df):
    df = df.dropna(subset=[c for c in df.columns if c != "conso"] + ["conso"])
    return df.assign(ecart=(df["conso"] - df["hier"]) / df["niveau"])


def decouper(df, p):
    t = df["datetime"]
    return {
        "train": df[t < p["train_end"]],
        "test": df[(t >= p["train_end"]) & (t < p["test_end"])],
        "prod": df[(t >= p["test_end"]) & (t < p["prod_end"])],
    }


def main():
    p = yaml.safe_load(open("params.yaml", encoding="utf-8"))["prepare"]
    brut = nettoyer(charger(RAW))
    df = avec_cible(construire(brut).assign(reseau="tetouan"))   # la premiere semaine n'a pas de passe : retiree
    OUT.mkdir(parents=True, exist_ok=True)
    parties = decouper(df, p)
    villes = autres_villes(p)
    parties["train"] = pd.concat([parties["train"], villes], ignore_index=True)
    print(f"autres villes    : {len(villes)} lignes ajoutees a train ({', '.join(p['autres_villes'])}, avant {p['fin_autres_villes']})")
    for nom, part in parties.items():
        part[COLONNES_SORTIE].to_csv(OUT / f"{nom}.csv", index=False)
        print(f"{nom:5s} : {len(part):6d} lignes, du {part['datetime'].min():%Y-%m-%d} au {part['datetime'].max():%Y-%m-%d}, "
              f"consommation moyenne a Tetouan {part[part['reseau'] == 'tetouan'].groupby('zone')['conso'].mean().round(0).astype(int).to_dict()} kW")
    secours = avec_cible(construire(brut, horizon=2).assign(reseau="tetouan"))
    for nom, part in decouper(secours, p).items():
        if nom != "prod":
            part[["datetime", "reseau"] + FEATURES_SECOURS + ["hier", "niveau", "conso", "ecart"]].to_csv(
                OUT / f"secours_{nom}.csv", index=False)
    print(f"variables        : {FEATURES}")


if __name__ == "__main__":
    main()
