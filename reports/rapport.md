# Tétouan Power — Journal des résultats (pour le rapport final)

Ce fichier garde les sorties réelles de chaque étape, au fur et à mesure.

## Partie 0 — Mise en place

- Projet `tetouan-power`, environnement `.venv` dédié (Python 3.11) : pandas 3.0.6,
  scikit-learn 1.9.1, MLflow 3.18.0, Prefect 3.9.5, FLAML 2.8.0, Evidently 0.7.23, SHAP 0.51.0.
- Problème rencontré : pandas 3.1.1 casse l'import d'Evidently 0.7.23
  (`cannot import name 'infer_dtype_from_object'`) → `pandas>=3.0,<3.1` dans `requirements.txt`.
- Données suivies par DVC : `data/raw/tetouan_power.csv` (md5 `03d1833b…`, 4 222 390 octets),
  poussées dans le remote local `C:\dvcstore` (`Cache and remote 'local' are in sync`).

## Partie 2 — Données

### Préparation (`src/prepare.py`)

```
nettoyage        : 52416 lignes -> 52416 (doublons et valeurs manquantes retires)
train :  21744 lignes, du 2017-01-01 au 2017-05-31, temperature moyenne  15.4 C, zone1 moyenne    31356
test  :   4320 lignes, du 2017-06-01 au 2017-06-30, temperature moyenne  22.1 C, zone1 moyenne    34606
prod  :   8928 lignes, du 2017-07-01 au 2017-08-31, temperature moyenne  26.5 C, zone1 moyenne    36133
variables        : ['temperature', 'humidity', 'wind_speed', 'general_diffuse_flows', 'diffuse_flows', 'hour', 'hour_sin', 'hour_cos', 'dayofweek', 'is_weekend']
cible            : zone1
```

Lecture :
- Données propres : aucune ligne retirée (pas de doublon, pas de valeur manquante).
- Découpage **chronologique** (jamais aléatoire pour une série temporelle) : entraînement
  janvier-mai (21 744 mesures), test juin (4 320), production simulée juillet-août (8 928).
- **La dérive est visible dès la préparation** : la température moyenne passe de 15,4 °C
  (entraînement) à 22,1 °C (juin) puis 26,5 °C (été), et la consommation moyenne de la zone 1
  de 31 356 à 36 133 (+15 %) : la climatisation fait monter la demande. Le modèle entraîné sur
  l'hiver et le printemps rencontrera en été des températures qu'il n'a presque jamais vues.
- Choix des variables : météo + calendrier (heure, heure en sinus/cosinus, jour de la semaine,
  week-end), toutes connues au moment de la prévision. Pas de mois : le modèle ne doit pas
  apprendre « juillet », qu'il n'a jamais vu à l'entraînement.

### Validation (`src/validate.py`)

46 contrôles sur les trois parties : colonnes attendues, nombre de lignes, valeurs manquantes,
bornes physiques de chaque variable, consommation strictement positive, pas de temps régulier de
10 minutes, ordre chronologique sans chevauchement. Résultat écrit dans `reports/validation.json` ;
le script sort avec le code 1 en cas d'échec (arrêt automatique de DVC et de Prefect).

```
OK    train  temperature dans [-10, 50]             min 3.25, max 35.46, 0 hors bornes
OK    train  zone1 > 0                              min 13896, 0 valeur(s) <= 0
OK    train  pas de temps regulier (10 min)         0 ecart(s) irregulier(s)
OK    test   temperature dans [-10, 50]             min 14.87, max 31.53, 0 hors bornes
OK    prod   temperature dans [-10, 50]             min 18.89, max 40.01, 0 hors bornes
OK    prod   humidity dans [0, 100]                 min 11.34, max 93.60, 0 hors bornes
OK    toutes ordre chronologique train < test < prod sans chevauchement
...
46 controles, 0 echec(s) -> DONNEES VALIDES
code de sortie : 0
```

Lecture :
- Les données sont valides : 46 contrôles, 0 échec, code de sortie 0.
- Aucun trou dans la série de janvier à août (pas de temps de 10 minutes partout). Le fichier
  compte 52 416 mesures, soit 364 jours × 144 : le jour manquant de 2017 se trouve après août, en
  dehors des périodes utilisées.
- La validation confirme la dérive sans la bloquer : les données d'été restent plausibles, mais
  sortent du domaine appris (température jusqu'à 40,0 °C en production contre 35,5 °C au maximum
  à l'entraînement ; minimum 18,9 °C en été contre 3,3 °C en hiver). C'est le rôle d'Evidently,
  plus tard, de mesurer ce changement de distribution : la validation vérifie que les données sont
  correctes, la surveillance de dérive vérifie qu'elles ressemblent encore à celles de
  l'entraînement.

### Pipeline DVC (`dvc.yaml`)

Deux étapes chaînées par leurs fichiers : `prepare` (dépend du script, du CSV brut et des
paramètres `prepare`, produit `data/prepared/`) → `validate` (dépend de `data/prepared/`, produit
la métrique `reports/validation.json`). Si la validation échoue (code 1), `dvc repro` s'arrête.

Premier lancement :

```
'data\raw\tetouan_power.csv.dvc' didn't change, skipping
Running stage 'prepare':
> python src/prepare.py
train :  21744 lignes, du 2017-01-01 au 2017-05-31, ...
Generating lock file 'dvc.lock'
Running stage 'validate':
> python src/validate.py
46 controles, 0 echec(s) -> DONNEES VALIDES
Updating lock file 'dvc.lock'
```

Deuxième lancement (rien n'a changé) :

```
Stage 'prepare' didn't change, skipping
Stage 'validate' didn't change, skipping
Data and pipelines are up to date.
```

```
dvc metrics show
Path                     nb_controles    nb_echecs    valide
reports\validation.json  46              0            True
```

DVC ne rejoue que ce qui a changé (empreintes enregistrées dans `dvc.lock`) ; le résultat de la
validation devient une métrique versionnée. Données préparées poussées dans le remote
(`dvc push` : 4 fichiers) ; pipeline commité (`ed8c623 pipeline: dvc.yaml prepare -> validate`).
