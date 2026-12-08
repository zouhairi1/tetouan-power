# Tétouan Power — Journal des résultats (pour le rapport final)

Ce fichier garde les sorties réelles de chaque étape, au fur et à mesure.

**À savoir** : Les parties 0 à 8 décrivent la construction de la chaîne avec le premier modèle (version 1), avec ses sorties réelles. Le modèle et l'API ont ensuite été améliorés : la partie 9 donne les résultats actuels.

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

## Partie 3 — Expériences

Serveur MLflow du projet lancé depuis `tetouan-power` (base `mlflow.db` et artefacts
`mlartifacts/` dans le projet), expérience `tetouan-power`. Module commun `src/commun.py` :
mêmes variables, mêmes 4 métriques pour tous les modèles (MAE et RMSE en kW, R², MAPE en %),
évaluation sur juin (test) **et** sur juillet-août (production simulée).

### Modèle de référence (`src/baseline.py`)

Prévision = consommation moyenne de l'entraînement pour chaque heure de la journée (24 valeurs).

```
moyenne par heure (kW) : {0: 28245, 1: 25330, ..., 5: 22531, ..., 12: 34505, ..., 19: 42784, 20: 43505, 21: 41846, 22: 38274, 23: 32945}
test  : MAE  4435.9 kW | RMSE  6313.5 kW | R2 0.2553 | MAPE 12.15 %
prod  : MAE  5079.0 kW | RMSE  5625.4 kW | R2 0.3589 | MAPE 13.97 %
run MLflow : c23f66873bf24d0786371ff69db13264
```

Lecture :
- Profil journalier net : creux vers 5 h (22 500 kW), pic du soir vers 20 h (43 500 kW).
- La baseline se trompe en moyenne de 12 % en juin et de 14 % en été : c'est le niveau à battre.
- **La dérive se voit déjà** : l'erreur moyenne (MAE) passe de 4 436 kW en juin à 5 079 kW en
  été (+15 %), et la MAPE de 12,2 % à 14,0 %. Le R² est pourtant meilleur en été (0,36 contre
  0,26) : le R² compare l'erreur à la variance de la période, plus forte en été ; c'est pourquoi on
  juge surtout sur la MAE et la MAPE.
- Graphiques (`reports/baseline_test.png`, `reports/baseline_prod.png`, première semaine) :
  - **Juin** : la courbe réelle présente un second pic vers minuit-1 h et un pic du soir plus
    tardif que la baseline ; ce comportement nocturne correspond très probablement au mois de
    Ramadan 2017 (fin mai à fin juin), absent des données d'entraînement.
  - **Juillet** : plus de pic nocturne, mais la consommation de l'après-midi et du soir dépasse
    nettement la baseline (jusqu'à +5 000 kW) : effet de la chaleur (climatisation).
  - Une simple moyenne par heure ne sait réagir ni à la température ni au calendrier : un
    modèle qui utilise la météo doit faire mieux.

### Forêt aléatoire et FLAML (`src/train.py`)

Paramètres dans `params.yaml` (section `train`) : forêt de 200 arbres, profondeur 20 ; FLAML avec
un budget de 30 essais (en nombre d'essais, donc reproductible), métrique MAE, graine 42.
Chaque modèle = un run MLflow (paramètres, métriques test et prod, durée, 2 graphiques, modèle).

Problème rencontré : FLAML 2.8 détecte le run MLflow actif et journalise de lui-même 30 runs
enfants (`flaml_child_0…29`) puis son modèle au format `skops`, qui échoue
(`The sklearn model could not be serialized in the skops serialization format`). Correction :
`mlflow_logging=False` dans `AutoML.fit` ; le script journalise lui-même le modèle au format
`cloudpickle` (même contournement qu'au TP 6). Les runs de la tentative ratée ont été supprimés.

```
foret    RandomForestRegressor        entraine en   2.6 s
   test  : MAE  3504.3 kW | RMSE  4740.6 kW | R2 0.5802 | MAPE  9.81 %
   prod  : MAE  4038.1 kW | RMSE  4625.3 kW | R2 0.5666 | MAPE 11.19 %
flaml    FLAML (lgbm)                 entraine en  17.1 s
   test  : MAE  3906.8 kW | RMSE  5276.8 kW | R2 0.4798 | MAPE 11.00 %
   prod  : MAE  4047.3 kW | RMSE  4618.6 kW | R2 0.5678 | MAPE 11.27 %

Comparaison (MAE en kW, plus petit = meilleur)
   modele         test     prod
   baseline     4435.9   5079.0
   foret        3504.3   4038.1
   flaml        3906.8   4047.3
```

FLAML a retenu un LightGBM (46 arbres, 66 feuilles, taux d'apprentissage 0,48).

| Modèle | MAE test | MAPE test | MAE prod | MAPE prod | Gain MAE test vs baseline |
|---|---|---|---|---|---|
| Baseline (moyenne par heure) | 4 436 | 12,15 % | 5 079 | 13,97 % | — |
| **Forêt aléatoire** | **3 504** | **9,81 %** | **4 038** | **11,19 %** | **−21 %** |
| FLAML (LightGBM) | 3 907 | 11,00 % | 4 047 | 11,27 % | −12 % |

Lecture :
- Les deux modèles battent nettement la baseline : utiliser la météo et le calendrier réduit
  l'erreur de 12 à 21 %.
- **La forêt est la meilleure sur le test** (MAE 3 504 kW, MAPE 9,8 %) et à égalité avec FLAML
  en été. Elle est aussi 6 fois plus rapide à entraîner (2,6 s contre 17,1 s).
- FLAML choisit son modèle sur les données d'entraînement (janvier-mai) : il optimise pour cette
  période et généralise moins bien à juin. Un AutoML n'est pas automatiquement meilleur qu'un
  modèle simple bien réglé (même constat qu'au TP 6).
- **La dérive pénalise tous les modèles** : la MAE de la forêt passe de 3 504 kW (juin) à
  4 038 kW (été), +15 %, exactement comme la baseline. C'est ce que la surveillance
  (Evidently) devra détecter et ce que le réentraînement (Prefect) devra corriger.
- Graphique `reports/foret_test.png` : contrairement à la baseline, la forêt suit le pic du soir
  et réagit aux variations d'un jour à l'autre ; elle sous-estime encore les pics nocturnes de
  juin (Ramadan).

### Registre de modèles (`src/register.py`)

Le script choisit automatiquement le run de plus petite MAE sur juin, l'enregistre dans le
registre MLflow et lui donne l'alias `production`, puis recharge le modèle par cet alias (comme
le fera l'API) pour une prévision de contrôle.

```
candidats (MAE test, kW) :
   foret    3504.3   run 80b9b1e3bb174d25991d2bc4b28006d6
   flaml    3906.8   run 07c60f2f9c6845118e5638a35b8c063a
Successfully registered model 'tetouan-power-zone1'.
Created version '1' of model 'tetouan-power-zone1'.
meilleur : foret (MAE test 3504.3 kW)
enregistre : tetouan-power-zone1 version 1, alias 'production'
prevision de controle (1er juin 00:00) : 34043.7 kW, reel : 38145.7 kW
```

- Modèle en production : `tetouan-power-zone1` version 1 (forêt aléatoire), chargé par
  `models:/tetouan-power-zone1@production`.
- L'avertissement « Run ... has no artifacts at artifact path 'model' » est normal avec MLflow 3 :
  les modèles sont stockés comme « logged models » (`models:/m-...`) et MLflow l'a retrouvé seul.
- Prévision de contrôle pour le 1er juin à minuit : 34 044 kW contre 38 146 kW réels ; l'écart
  correspond au pic nocturne de Ramadan déjà observé.
- Capture : `images_report/model_registry.png`.

## Partie 4 — Pipelines (Prefect)

### Workflow de réentraînement (`flows/retrain.py`)

Flow `reentrainement-tetouan`, 5 tâches observables : `donnees` (`dvc repro` : préparation +
46 contrôles, 2 réessais) → `entrainer` (`src/train.py`) → `controler` (règle de qualité :
battre la baseline et MAPE juin ≤ 11 %, seuil dans `params.yaml`) → `promouvoir`
(`src/register.py`, alias `production`) → `notifier`.

Problème rencontré : lancé par Prefect, `src/train.py` plantait avec
`UnicodeEncodeError: 'charmap' codec can't encode character '\U0001f3c3'` : sous Windows, la sortie
d'un sous-processus redirigée est en cp1252 et MLflow y écrit un emoji. Correction : le flow lance
les commandes en UTF-8 (`PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`).

```
Flow run 'benign-magpie' - Beginning flow run 'benign-magpie' for flow 'reentrainement-tetouan'
Task run 'donnees-056' - validation : 46 controles, 0 echec(s)
Task run 'entrainer-641' - foret 3504.3 / 4038.1 ; flaml 3906.8 / 4047.3 (MAE test / prod)
Task run 'controler-b51' - foret : MAE 3504.3 kW < baseline 4435.9 kW et MAPE 9.81 % <= 11.0 % : modele accepte
Task run 'promouvoir-aa0' - enregistre : tetouan-power-zone1 version 2, alias 'production'
Task run 'notifier-52b' - NOTIFICATION equipe : modele foret en production, MAE juin 3504.3 kW, MAPE 9.81 %
Flow run 'benign-magpie' - Finished in state Completed()
```

- Toute la chaîne (données → modèle en production) tourne en une commande, en environ 80 s.
- Grâce à la graine fixe, le réentraînement redonne exactement le même modèle (MAE 3 504,3 kW) ;
  chaque réentraînement crée pourtant une nouvelle version traçable dans le registre (version 2).
- Capture : `images_report/perfect.png` (graphe des 5 tâches du run `benign-magpie`).

### Déploiement planifié et worker

```powershell
prefect --no-prompt deploy flows/retrain.py:reentrainement `
  --name tetouan-hebdomadaire --pool pool-tetouan --cron "0 6 * * 1"
prefect worker start --pool pool-tetouan
```

- Déploiement `reentrainement-tetouan/tetouan-hebdomadaire`, pool `pool-tetouan`, statut
  **Ready**, planification « At 06:00 AM, only on Monday » ; prochaine exécution automatique :
  `vehement-avocet`, lundi 30/11/2026 à 06:00. Identifiant du déploiement :
  `c1af317d-a34b-4edb-ad72-6645a6e54dfc`.
- Le worker (`ProcessWorker 65fad2ca…`) exécute les runs planifiés ; il a créé lui-même le pool
  `pool-tetouan` (type process).
- Exécution déclenchée depuis l'interface (Run → Quick run), sans aucune commande :

```
Worker 'ProcessWorker 65fad2ca-...' submitting flow run '96723274-...'
Flow run 'crystal-seagull' - Executing deployment step: set_working_directory
Flow run 'crystal-seagull' - Beginning flow run 'crystal-seagull' for flow 'reentrainement-tetouan'
Task run 'donnees-453' - validation : 46 controles, 0 echec(s)
Task run 'controler-d96' - foret : MAE 3504.3 kW < baseline 4435.9 kW et MAPE 9.81 % <= 11.0 % : modele accepte
Task run 'promouvoir-f00' - enregistre : tetouan-power-zone1 version 3, alias 'production'
Task run 'notifier-407' - NOTIFICATION equipe : modele foret en production, MAE juin 3504.3 kW, MAPE 9.81 %
Flow run 'crystal-seagull' - Finished in state Completed()
```

- Run `crystal-seagull` : Completed, 5 tâches, 1 min 18 s. Le modèle en production passe en
  version 3 (même forêt, nouvelle version traçable).
- Dans la sortie du worker, l'emoji de MLflow s'affiche `\U0001f3c3` au lieu de planter : la
  correction UTF-8 fonctionne aussi quand c'est le worker qui exécute le flow.
- Le serveur Prefect montre aussi l'ancien déploiement du TP 7 (`reentrainement-fraude`,
  `pool-tp`) : on distingue les deux par le nom du flow et du pool.
- Capture : `images_report/prefect_deployment.png` (page du déploiement, planification et run
  vert).

## Partie 7 — Suivi en production

### Dérive des données (`monitoring/drift.py`, Evidently 0.7)

Référence : entraînement (janvier-mai). Variables surveillées : les 5 variables météo (le
calendrier a toujours la même distribution). Méthode Evidently : distance de Wasserstein
normalisée, dérive d'une variable si score ≥ 0,1 ; dérive du jeu si ≥ 50 % des variables dérivent
(`params.yaml`, section `monitoring`). Sorties : rapport interactif
`monitoring/drift_<periode>.html`, image `reports/drift_<periode>.png`, résultat
`reports/drift_<periode>.json` (lu par Prefect).

Deux formats pour le même résultat :

| Fichier | Contenu | Usage |
|---|---|---|
| `monitoring/drift_test.html`, `monitoring/drift_prod.html` | rapport Evidently interactif (zoom, survol, détail par variable) | exploration, à ouvrir dans un navigateur |
| `reports/drift_test.png`, `reports/drift_prod.png` | même comparaison en image fixe : distributions entraînement vs période, score et verdict par variable | présentation (diapositives), enregistrée directement dans le dépôt |

Le fichier `drift_prod.png` montre la même chose que `drift_prod.html` (mêmes données, mêmes
scores, même verdict) ; le HTML ajoute seulement l'interactivité et les détails d'Evidently.

Juin (test) :

```
variable                moy. ref moy. test    score  seuil  derive
temperature                 15.4      22.1    1.582   0.10  OUI
humidity                    70.0      68.6    0.098   0.10  non
wind_speed                   1.1       1.6    0.258   0.10  OUI
general_diffuse_flows      169.6     279.6    0.430   0.10  OUI
diffuse_flows               92.4     103.8    0.107   0.10  OUI
4/5 variables en derive (80%) -> DERIVE DETECTEE : reentrainement conseille
```

Été (production simulée) :

```
variable                moy. ref moy. prod    score  seuil  derive
temperature                 15.4      26.5    2.595   0.10  OUI
humidity                    70.0      61.8    0.586   0.10  OUI
wind_speed                   1.1       4.6    1.801   0.10  OUI
general_diffuse_flows      169.6     260.9    0.359   0.10  OUI
diffuse_flows               92.4      71.3    0.202   0.10  OUI
5/5 variables en derive (100%) -> DERIVE DETECTEE : reentrainement conseille
```

Lecture :
- La dérive est **progressive** : 4 variables sur 5 dérivent dès juin, toutes en été.
- **La température est la plus touchée** : score 1,58 en juin puis 2,60 en été (moyenne
  15,4 → 26,5 °C) ; c'est elle qui fait monter la consommation (climatisation).
- Le **vent** change aussi fortement en été (moyenne 1,1 → 4,6 m/s, score 1,80), et l'humidité
  baisse (70 → 62 %) : l'été de Tétouan est plus sec et plus venteux que l'hiver-printemps.
- Lien avec les performances : c'est exactement sur ces périodes que l'erreur des modèles
  augmente (MAE de la forêt +15 % en été). Evidently détecte le problème **sans attendre de
  connaître la vraie consommation** : la dérive des entrées est un signal précoce.

Images (`reports/drift_test.png`, `reports/drift_prod.png`, copiées dans `images_report/`) :
- **Température** : en été, les deux distributions sont presque disjointes (entraînement centré
  sur 15 °C, été sur 25-27 °C, jusqu'à 40 °C) : le modèle n'a quasiment jamais vu ces valeurs.
- **Vent** : le capteur ne prend en pratique que deux niveaux (≈ 0,1 et ≈ 4,9 m/s). En hiver-printemps
  la valeur basse domine ; en été c'est presque toujours la valeur haute, d'où le score élevé.
- **Humidité** : stable en juin (score 0,10, juste sous le seuil : verdict « stable » en vert),
  plus sèche en été.
- **Rayonnement** (deux variables) : plus de valeurs élevées en été (journées plus longues et plus
  ensoleillées).

### Réentraînement déclenché par la dérive (`flows/drift_retrain.py`)

Flow Prefect `reentrainement-sur-derive`, 8 tâches : `surveiller` (Evidently) → si dérive :
`elargir_fenetre` (entraînement janvier-juin, test juillet, production août, dans `params.yaml`)
→ `donnees` (`dvc repro`) → `entrainer_challenger` (baseline, forêt, FLAML) →
`comparer_champion` → `promouvoir_run` → `notifier` → `surveiller` (après).
Règle **champion / challenger** : le nouveau modèle n'est promu que s'il bat, sur la **même**
période de test (juillet), la baseline **et** le modèle actuellement en production.

Run `generous-rooster` (Completed, 8 tâches, 1 min 49 s) :

```
derive avant : 5/5 variables (100%) -> DERIVE
nouvelle fenetre : entrainement < 2017-07-01, test < 2017-08-01, production < 2017-09-01
validation : 46 controles, 0 echec(s)
Comparaison (MAE en kW)   test (juillet)   prod (aout)
   baseline                   4431.8          4665.5
   foret                      3853.7          4441.4
   flaml                      4048.6          4208.9
meme periode de test : baseline 4431.8 kW | champion (production) 3952.9 kW | challenger foret 3853.7 kW
challenger accepte : erreur reduite de 2.5 % par rapport au champion
enregistre : tetouan-power-zone1 version 4, alias 'production'
derive apres : 5/5 variables (100%) -> DERIVE
Flow run 'generous-rooster' - Finished in state Completed()
```

Scores de dérive sur la période surveillée, avant (juillet-août vs janvier-mai) et après
(août vs janvier-juin) :

| Variable | Avant | Après |
|---|---|---|
| temperature | 2,595 | 1,938 |
| humidity | 0,586 | 0,307 |
| wind_speed | 1,801 | 1,683 |
| general_diffuse_flows | 0,359 | 0,162 |
| diffuse_flows | 0,202 | 0,196 |

Lecture :
- La chaîne complète a tourné **sans intervention** : détection de la dérive → nouvelles données
  → réentraînement → comparaison au modèle en production → promotion (version 4).
- **Champion / challenger** : sur juillet, l'ancien modèle (entraîné sur janvier-mai) fait
  3 953 kW d'erreur moyenne ; le nouveau, qui a vu juin, fait 3 854 kW (−2,5 %). Le gain est
  modeste mais réel, et surtout **mesuré sur la même période** : sans cette règle, on aurait comparé
  3 854 kW (juillet) à 3 504 kW (juin) et refusé à tort le nouveau modèle.
- **La dérive diminue mais ne disparaît pas** : tous les scores baissent (température
  2,60 → 1,94, humidité 0,59 → 0,31, rayonnement 0,36 → 0,16), car le modèle connaît désormais le
  début de l'été. Il reste 5/5 variables au-dessus du seuil : un seul mois chaud (juin) ne suffit pas
  à représenter juillet-août. En production réelle, le prochain réentraînement (hebdomadaire ou
  sur dérive) intégrerait juillet, et l'écart continuerait à se réduire.
- Limite observée : la prévision de contrôle du 1er juillet à minuit surestime (42 871 kW contre
  36 384 kW réels) ; le modèle a appris les nuits de Ramadan de juin, qui ne se répètent pas en
  juillet. Les fêtes et périodes particulières mériteraient une variable de calendrier dédiée.
- Images : `images_report/drift_prod.png` (avant), `images_report/drift_prod_apres.png` (après).
- Le dépôt garde l'état d'avant la démonstration (commit précédent) : `git checkout` permet de
  revenir à la fenêtre janvier-mai.

## Partie 6 — Service (API REST FastAPI)

### Export du modèle (`src/export_model.py`)

Le modèle `production` est copié du registre MLflow vers `models/model.pkl` (+ `model_info.json`) :
l'API charge ce fichier et **ne dépend pas du serveur MLflow** (leçon du TP 6, où le service
tombait avec la plateforme).

```
exporte : tetouan-power-zone1 version 4 (RandomForestRegressor) -> models/model.pkl (362.0 Mo)
infos   : {'nom': 'tetouan-power-zone1', 'version': '4', 'run_id': '1b8533c2d22b4d1997e13e9c19dc9a17',
           'type': 'RandomForestRegressor', 'variables': [...], 'test_mae': '3853.7'}
```

Point d'attention : la forêt (200 arbres, profondeur 20) pèse **362 Mo** ; c'est lourd pour une
image Docker. Correction : export compressé (`joblib.dump(..., compress=3)`) → **92 Mo**
(−75 %), avec **exactement les mêmes prévisions** (33 823,2 kW avant et après pour la même
requête) et les 6 tests toujours verts.

### API (`api/main.py`) et tests (`tests/test_api.py`)

API construite en six étapes (TP 10) : modèle chargé une seule fois ; schéma d'entrée `Mesure`
(horodatage + 5 variables météo, bornes, champs inconnus refusés) ; schéma de sortie `Prevision` ;
routes `/health`, `/v1/model-info`, `/v1/predict` ; journal sans données d'entrée ; tests.
Le client envoie des données naturelles (date et météo) : l'API calcule elle-même les variables
temporelles (heure, sinus/cosinus, jour, week-end), exactement comme `src/prepare.py`.

```
python -m pytest -q
......                                                                   [100%]
6 passed, 1 warning in 4.46s
```

```
GET  /health          -> {"statut":"ok","modele_charge":true}
GET  /v1/model-info   -> {"nom":"tetouan-power-zone1","version_modele":"4","type":"RandomForestRegressor",
                          "variables_entree":["horodatage","temperature","humidity","wind_speed",
                          "general_diffuse_flows","diffuse_flows"],"mae_test_kw":"3853.7"}
POST /v1/predict      (15 juillet 2017, 14 h 30, 31,5 °C, 45 % d'humidité)
                      -> {"consommation_kw":33823.2,"zone":"zone1","version_modele":"4","id_requete":"01b14ca4"}
```

- Les 6 tests passent : santé, prévision plausible, et 4 refus du schéma (température hors
  bornes, champ manquant, champ inconnu, date invalide → 422). L'avertissement
  `StarletteDeprecationWarning` (httpx) est sans effet.
- Prévision d'un après-midi chaud de juillet : 33 823 kW, dans l'ordre de grandeur observé
  (moyenne de juillet-août : 36 133 kW). La réponse indique la version du modèle (4) et un
  identifiant de requête, que l'on retrouve dans le journal du serveur.

Codes HTTP :

```
temperature 80            -> 422   (donnee refusee : hors bornes, le message dit pourquoi)
GET sur /v1/predict       -> 405   (bonne adresse, mauvaise methode)
ancienne route /predict   -> 404   (adresse inconnue : seules les routes /v1 existent)
```

Documentation automatique `http://localhost:8000/docs` (capture `images_report/api_docs.png`) :
le contrat de l'API est généré à partir des schémas ; « Try it out » envoie une vraie requête
(réponse 200, `consommation_kw` 34 182,1, version 4). L'exemple pré-rempli par la page utilise les
valeurs limites des bornes (−10 °C, 100 % d'humidité…) : elles sont acceptées car les bornes sont
incluses.

### Mesure de charge (`tests/charge.py`, 400 requêtes, 20 clients simultanés)

Premier essai :

```
1 processus  : 400 requetes, 20 clients : 9 req/s, mediane 2112.9 ms, p95 2403.5 ms
2 processus  : 400 requetes, 20 clients : 9 req/s, mediane 2117.3 ms, p95 2339.7 ms
```

Problème : seulement 9 requêtes par seconde, 2 secondes par prévision, et le second processus ne
change rien. Cause : la forêt a été entraînée avec `n_jobs=-1` (tous les cœurs). Dans l'API, chaque
prévision d'une seule ligne répartit ses 200 arbres sur tous les cœurs : avec 20 clients
simultanés, les requêtes se disputent les mêmes cœurs, le coût de coordination domine et ajouter
un processus n'aide pas (les cœurs sont déjà saturés). Correction : `modele.n_jobs = 1` dans
l'API ; le parallélisme vient des processus (`--workers`), pas de chaque requête.

Deuxième essai, avec `n_jobs = 1` :

```
1 processus  : 400 requetes, 20 clients : 9 req/s,  mediane 2076.9 ms, p95 2328.0 ms
2 processus  : 400 requetes, 20 clients : 10 req/s, mediane 2076.0 ms, p95 2184.5 ms
```

Diagnostic (mesure directe, hors API) : **une prévision de la forêt prend 50 ms**, même avec un seul
cœur. Le modèle est très lourd : 200 arbres de profondeur 20, environ 25 000 nœuds par arbre. Un
processus Python ne peut donc pas dépasser une vingtaine de prévisions par seconde ; avec 20
clients simultanés, chaque requête attend son tour, d'où une médiane de 2 secondes (20 × ~100 ms
avec le coût de l'API).

Pourquoi `--workers 2` n'améliore rien ici : sous Windows, uvicorn lance bien 2 processus, mais le
système ne répartit pas les connexions entre eux (pas de partage de port équilibré comme sous
Linux) ; un seul processus reçoit en pratique la charge. La montée en charge se mesurera dans
Kubernetes (partie 8), avec plusieurs répliques sous Linux.

Conclusions :
- Pour l'usage réel, la latence est suffisante : la zone 1 a besoin d'**une prévision toutes les
  10 minutes**, pas de centaines par seconde ; 50 ms par prévision est largement acceptable.
- Mais c'est un vrai **compromis précision / coût** (même constat qu'au TP 6, H2O contre FLAML) :
  la forêt est la plus précise (MAE juillet 3 854 kW contre 4 049 kW pour FLAML), mais elle pèse
  92 Mo compressée et coûte 50 ms par prévision. Pour un service à fort trafic, on choisirait un
  modèle plus léger (LightGBM de FLAML, forêt moins profonde) en acceptant un peu plus d'erreur.

## Partie 6 bis — Sécurité de l'API (les 8 pratiques du TP 10)

| # | Pratique | Mise en œuvre |
|---|---|---|
| 1 | HTTPS | certificat local `trustme` (`certs/`), `uvicorn --ssl-certfile/--ssl-keyfile`, port 8443 |
| 2 | Clé d'API | en-tête `X-API-Key`, `secrets.compare_digest` (temps constant) ; `/health` reste sans clé pour les sondes |
| 3 | Secrets hors du code | clé de 43 caractères aléatoires (`secrets.token_urlsafe(32)`) dans `.env`, lue par `os.environ`, `.env` et `certs` exclus de Git |
| 4 | Validation | schéma `Mesure` (types, bornes, champs inconnus refusés) |
| 5 | Limite de débit | 60 requêtes par minute et par clé, puis 429 |
| 6 | Erreurs discrètes | gestionnaire global : `{"detail": "erreur interne", "id_requete": ...}`, détail seulement dans le journal |
| 7 | Conteneur non root | Dockerfile (partie 5) |
| 8 | Journal sans données | seulement id, version, kW et durée |

Lancement : `uvicorn api.main:app --port 8443 --env-file .env --ssl-certfile certs/server.pem --ssl-keyfile certs/server.key`

Tests automatiques (10, dont 4 de sécurité : sans clé, mauvaise clé, limite de débit, erreur
discrète) :

```
python -m pytest -q
..........                                                               [100%]
10 passed, 1 warning in 6.49s
```

Vérifications sur le serveur HTTPS :

```
--- 1. HTTPS, /health
{"statut":"ok","modele_charge":true}
--- 2. cle d'API
sans cle          -> 401
cle 'admin'       -> 401
{"consommation_kw":33823.2,"zone":"zone1","version_modele":"4","id_requete":"e065f285"}  <- bonne cle
--- 1 bis. HTTP non chiffre refuse
HTTP sur port 8443 -> 000
--- 5. limite de debit (70 requetes)
Name Count
200     59
429     11
--- 4. validation
temperature 80    -> 429
--- 3. secret hors du code et de Git
cle dans le code : False
fichiers ignores par Git : .env, certs
```

Lecture :
- **HTTPS** : le service répond en HTTPS ; une requête en HTTP non chiffré sur le même port est
  refusée (`000` : aucune réponse).
- **Clé d'API** : sans clé ou avec une clé devinée (`admin`) → 401 ; avec la vraie clé → 200 et la
  même prévision qu'avant la sécurisation (33 823,2 kW).
- **Limite de débit** : sur 70 requêtes rapides, 59 acceptées puis **11 refusées (429)** : la
  limite de 60 par minute est respectée (la requête « bonne clé » juste avant comptait déjà).
- La requête « température 80 » a reçu **429 et non 422** : elle est arrivée pendant la même minute,
  la limite de débit est donc vérifiée avant même de regarder les données. Le refus 422 de cette
  donnée est prouvé par les tests automatiques (`test_temperature_hors_bornes`).
- **Secrets** : la clé n'apparaît dans aucun fichier de code, et `.env` / `certs` sont ignorés par
  Git.
- **Journal (pratique 8)** : lignes réellement écrites par l'API pour une prévision réussie et
  pour une erreur interne provoquée :

  ```
  INFO prevision id=472f96ef version=4 kw=33823 duree_ms=99.9
  ERROR erreur id=b13455c7 AttributeError
  donnees sensibles trouvees dans le journal : aucune
  ```

  Le journal contient l'identifiant de requête, la version, la prévision et la durée ; ni la clé,
  ni la date, ni les mesures météo envoyées. En cas d'erreur, seul le type d'erreur est journalisé
  côté serveur, et le client reçoit le même identifiant (`id_requete`) pour signaler le problème.
- Problème rencontré : `curl` de Windows (Schannel) refusait le certificat local
  (`CERT_TRUST_REVOCATION_STATUS_UNKNOWN`) car il tente une vérification de révocation en ligne,
  impossible pour un certificat local ; option `--ssl-no-revoke` (le certificat reste vérifié avec
  `--cacert`).

## Partie 5 — Packaging (Docker)

Fichiers : `Dockerfile` (Python 3.11 slim, bibliothèques d'abord puis code et modèle, utilisateur
non root `app`, aucune clé dans l'image), `.dockerignore` (exclut `.env`, `certs`, `.venv`,
`data`, `mlflow.db`, `tests`…), `requirements-api.txt` (seulement les 7 bibliothèques du service,
aux versions exactes de l'entraînement : scikit-learn 1.9.1, pandas 3.0.6, numpy 2.4.6,
FastAPI 0.150.0, uvicorn 0.54.0, joblib 1.6.0, pydantic 2.14.4).

Problème rencontré : `docker build` ne produisait **aucune sortie**. Cause : un fichier vide nommé
`docker` (0 octet, sans extension, créé le 02/03/2026) dans `C:\WINDOWS\system32` ; PowerShell le
trouve avant le vrai `docker.exe` et « ouvre » ce fichier vide. Contournement : taper
`docker.exe` (ou supprimer ce fichier en administrateur).

### Construction de l'image

```
docker.exe build -t tetouan-power:1.0 .
[+] Building 497.6s (12/12) FINISHED
 => [1/7] FROM docker.io/library/python:3.11-slim                       12.7s
 => [internal] load build context  transferring context: 92.00MB        4.8s
 => [4/7] RUN pip install --no-cache-dir -r requirements-api.txt        450.3s
 => [5/7] COPY api/ ./api/                                               0.3s
 => [6/7] COPY models/model.pkl models/model_info.json ./models/         2.1s
 => [7/7] RUN useradd --create-home app                                  0.8s
 => => naming to docker.io/library/tetouan-power:1.0

docker.exe images tetouan-power
IMAGE               ID             DISK USAGE   CONTENT SIZE
tetouan-power:1.0   ee0fc87fda2a        886MB          251MB
```

- Image `tetouan-power:1.0` : 886 Mo sur le disque, 251 Mo compressés (taille à transférer vers un
  registre).
- Contexte envoyé à Docker : 92 Mo, c'est-à-dire presque uniquement le modèle compressé : le
  `.dockerignore` a bien écarté les données, l'environnement virtuel et la base MLflow.
- L'installation des bibliothèques prend 7 min 30 la première fois (scikit-learn, pandas, numpy) ;
  grâce à l'ordre des couches, une nouvelle version du code ou du modèle ne la refait pas : seules
  les étapes 5 à 7 sont rejouées (quelques secondes).

### Aucun secret dans l'image (pratique 3)

```
docker.exe history --no-trunc tetouan-power:1.0 | Select-String API_KEY
(aucune ligne)
docker.exe run --rm tetouan-power:1.0 printenv API_KEY
(aucune valeur ; Docker affiche seulement "Debug this container error with Gordon")
```

- Aucune couche de l'image ne contient `API_KEY` (contrairement au `Dockerfile.mauvais` du TP 10,
  où `docker history` révélait la clé).
- Dans un conteneur lancé sans `--env-file`, la variable n'existe pas : `printenv` ne renvoie rien
  et sort avec le code 1, ce que Docker signale comme une « erreur du conteneur ». C'est le résultat
  attendu : la clé n'est fournie qu'au lancement.

### Conteneur en marche

```
docker.exe run -d --name tetouan-api -p 8081:8000 --env-file .env tetouan-power:1.0
83610f3022af7d593b87f58c33f2fbeb8337824dac375f542c44abcdfe30343b

docker.exe ps --filter name=tetouan-api
CONTAINER ID   IMAGE               COMMAND                  STATUS          PORTS                    NAMES
83610f3022af   tetouan-power:1.0   "uvicorn api.main:ap…"   Up 14 seconds   0.0.0.0:8081->8000/tcp   tetouan-api

curl.exe -s http://localhost:8081/health
{"statut":"ok","modele_charge":true}

curl.exe -s -X POST http://localhost:8081/v1/predict ... -H "X-API-Key: $CLE"
{"consommation_kw":33823.2,"zone":"zone1","version_modele":"4","id_requete":"f7ae1424"}
```

- Le conteneur démarre, charge le modèle et répond sur le port 8081 de la machine (port 8000 dans
  le conteneur).
- La clé est fournie **au lancement** (`--env-file .env`) et non dans l'image.
- **Même prévision au kW près (33 823,2 kW)** que l'API lancée directement sous Windows : grâce aux
  versions figées de `requirements-api.txt`, le modèle se comporte à l'identique dans l'image
  Linux. C'est la reproductibilité que l'on attend du packaging.

### Conteneur sans privilèges (pratique 7) et journal

```
docker.exe exec tetouan-api whoami
app
docker.exe exec tetouan-api touch models/modele_pirate.pkl
touch: cannot touch 'models/modele_pirate.pkl': Permission denied
docker.exe logs tetouan-api --tail 5
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     172.17.0.1:39012 - "GET /health HTTP/1.1" 200 OK
2026-11-28 16:50:45,551 INFO prevision id=f7ae1424 version=4 kw=33823 duree_ms=48.9
INFO:     172.17.0.1:46682 - "POST /v1/predict HTTP/1.1" 200 OK
```

- Le service tourne avec l'utilisateur ordinaire `app`, pas `root` (lignes `useradd` et
  `USER app` du `Dockerfile`).
- Un attaquant qui prendrait la main dans le conteneur ne pourrait pas déposer un faux modèle à
  côté du vrai : **Permission denied**. Le modèle de production ne peut pas être remplacé depuis
  l'intérieur du conteneur.
- Le journal du conteneur montre la prévision (`id=f7ae1424`, la même que la réponse reçue par le
  client) avec sa version, sa valeur et sa durée (48,9 ms, cohérent avec la mesure de 50 ms), sans
  aucune donnée envoyée par le client ni la clé.
- Bilan : les **8 pratiques de sécurité du TP 10** sont en place dans le service conteneurisé.

## Partie 8 — Infra (Kubernetes avec kind)

Manifestes : `k8s/deployment.yaml` (2 répliques ; clé lue dans un Secret Kubernetes ;
`runAsNonRoot` + `runAsUser: 1000` ; ressources 512 Mi réservés / 1 Gi maximum ; sonde de
disponibilité et sonde de vie sur `/health`) et `k8s/service.yaml` (adresse stable, port 80 →
8000, répartition des requêtes entre les répliques).

```
kind create cluster --name tetouan
 ✓ Ensuring node image (kindest/node:v1.37.0)
 ✓ Preparing nodes  ✓ Writing configuration  ✓ Starting control-plane
 ✓ Installing CNI   ✓ Installing StorageClass
Set kubectl context to "kind-tetouan"

kind load docker-image tetouan-power:1.0 --name tetouan
Image: "tetouan-power:1.0" ... not yet present on node "tetouan-control-plane", loading...

kubectl create secret generic tetouan-api-key --from-env-file=.env
secret/tetouan-api-key created

kubectl apply -f k8s/
deployment.apps/tetouan-api created
service/tetouan-api created

kubectl get pods -w
NAME                           READY   STATUS    RESTARTS   AGE
tetouan-api-7997895985-4l9lp   1/1     Running   0          18s
tetouan-api-7997895985-sfnzz   1/1     Running   0          18s
```

- Cluster local `tetouan` (Kubernetes v1.37 dans Docker), distinct d'un ancien cluster kind déjà
  présent sur le poste.
- L'image est chargée directement dans le nœud (`imagePullPolicy: IfNotPresent`) : pas besoin de
  registre en ligne.
- La clé d'API passe du fichier `.env` à un **Secret Kubernetes** : elle n'apparaît dans aucun
  manifeste versionné.
- Les **2 répliques** sont prêtes (`1/1 Running`) en 18 s : la sonde de disponibilité n'a laissé
  passer le trafic qu'une fois le modèle chargé.

### Tests dans le cluster

Prévision via le Service (tunnel `kubectl port-forward service/tetouan-api 8082:80`) :

```
curl.exe -s -X POST http://localhost:8082/v1/predict ... -H "X-API-Key: $CLE"
{"consommation_kw":33823.2,"zone":"zone1","version_modele":"4","id_requete":"c1babad9"}
```

Répartition de la charge : 100 requêtes envoyées depuis l'intérieur du cluster vers l'adresse du
Service (`http://tetouan-api`), comme le ferait un autre service interne :

```
reponses : {200: 100}
pod/tetouan-api-7997895985-4l9lp : 49 previsions
pod/tetouan-api-7997895985-sfnzz : 52 previsions
```

- Même prévision (33 823,2 kW) sous Windows, dans Docker et dans Kubernetes.
- Les 100 requêtes ont réussi et **le Service les a réparties à peu près à moitié** entre les deux
  répliques (49 et 52 ; le total de 101 inclut la requête du tunnel). C'est la montée en charge
  que `--workers 2` ne permettait pas sous Windows (partie 6) : chaque réplique ajoutée sert sa
  part du trafic.

Auto-réparation : un pod est supprimé à la main, comme s'il était tombé en panne.

```
kubectl delete (kubectl get pods -o name | Select-Object -First 1)
pod "tetouan-api-7997895985-4l9lp" deleted from default namespace

kubectl get pods            (immediatement)
NAME                           READY   STATUS    RESTARTS   AGE
tetouan-api-7997895985-rpfxr   1/1     Running   0          12s
tetouan-api-7997895985-sfnzz   1/1     Running   0          6m23s

kubectl get pods            (40 s plus tard)
tetouan-api-7997895985-rpfxr   1/1     Running   0          49s
tetouan-api-7997895985-sfnzz   1/1     Running   0          7m
```

- Kubernetes a **recréé automatiquement** un nouveau pod (`rpfxr`) pour revenir aux 2 répliques
  demandées ; il était prêt en 12 s.
- Pendant ce temps, l'autre réplique (`sfnzz`) continuait de servir : le service n'a jamais été
  totalement indisponible. C'est la différence avec le TP 6, où l'arrêt du serveur H2O faisait
  tomber le service : ici, la panne d'un conteneur est réparée sans intervention.

## Partie 7 (suite) — Explicabilité (SHAP, `src/explain.py`)

Modèle expliqué : `tetouan-power-zone1` version 4 (forêt), TreeExplainer (exact pour les arbres).
Les 3 codages de l'heure (`hour`, `hour_sin`, `hour_cos`) sont additionnés en une variable
« heure » dans les tableaux. Une explication prend environ 2 s (arbres très profonds) : la vue
globale porte sur 60 lignes de juillet (paramètre `explain.n_global`).

### Explications locales : le pic et le creux de juillet

```
--- pic : 2017-07-24 20:10:00  (29.1 C, reel 51540 kW)
moyenne du modele   :     31894 kW
   heure                     +11239 kW
   general_diffuse_flows       +794 kW
   temperature                 +742 kW
   humidity                    +368 kW
   dayofweek                   +123 kW
   wind_speed                   +77 kW
   diffuse_flows                -33 kW
   is_weekend                   +18 kW
base + contributions :     45222 kW = prevision 45222 kW
--- creux : 2017-07-01 06:10:00  (19.7 C, reel 20304 kW)
moyenne du modele   :     31894 kW
   heure                     -11411 kW
   temperature                 +869 kW
   general_diffuse_flows       +280 kW
   dayofweek                   +272 kW
   wind_speed                  -124 kW
   diffuse_flows               -121 kW
   is_weekend                   -11 kW
   humidity                      -2 kW
base + contributions :     21645 kW = prevision 21645 kW
```

- **Propriété d'efficacité vérifiée** dans les deux cas : moyenne du modèle (31 894 kW) + somme
  des contributions = prévision exacte (45 222 kW et 21 645 kW).
- **Pic du lundi 24 juillet à 20 h 10** (consommation réelle record de 51 540 kW) : l'heure de la
  soirée explique à elle seule +11 239 kW ; la météo n'ajoute qu'environ +2 000 kW (rayonnement,
  29 °C, air sec). Le modèle prévoit 45 222 kW : il **sous-estime ce pic exceptionnel de 12 %**
  (−6 318 kW) ; les records sont difficiles à prévoir avec seulement la météo et l'heure.
- **Creux du 1er juillet à 6 h 10** : l'heure du petit matin retire −11 411 kW ; la température,
  déjà de 19,7 °C à l'aube, remonte un peu la prévision (+869 kW). Prévision 21 645 kW pour
  20 304 kW réels (+7 %).
- Phrase pour un gestionnaire du réseau : « Le 24 juillet à 20 h, la forte consommation s'explique
  surtout par l'heure du pic du soir ; la chaleur et l'ensoleillement de la journée l'augmentent
  encore d'environ 2 000 kW. »

### Importance globale (60 lignes de juillet, 42 s)

```
   heure                     6336 kW  (70%)
   temperature                901 kW  (10%)
   general_diffuse_flows      747 kW  (8%)
   humidity                   337 kW  (4%)
   dayofweek                  334 kW  (4%)
   diffuse_flows              227 kW  (3%)
   wind_speed                 125 kW  (1%)
   is_weekend                  16 kW  (0%)
```

- **L'heure de la journée explique 70 %** des écarts à la moyenne : la consommation de la zone 1
  suit avant tout le rythme quotidien (creux à l'aube, pic du soir).
- La **température arrive en 2e position (10 %)**, devant le rayonnement (8 %) ; le week-end
  n'a presque aucun effet en été.
- Lien avec la dérive : à l'intérieur de juillet, la température ne déplace la prévision que d'un
  à trois milliers de kW ; mais d'une saison à l'autre, c'est elle qui change le plus (15 °C → 26 °C,
  partie 7), et le modèle n'avait jamais vu ces valeurs : c'est pourquoi la dérive dégrade la
  précision alors que la température ne « pèse » que 10 %.

### Effet de la température selon l'heure (`reports/shap_temperature.png`)

- Les contributions les plus fortes de la température (+1 500 à +3 000 kW) apparaissent **la nuit
  et tôt le matin** (couleurs claires, 22-25 °C) : une nuit chaude fait consommer davantage
  (climatisation, ventilation), alors qu'habituellement la nuit est fraîche.
- En journée, l'effet est plus dispersé (de −1 700 à +1 700 kW) : l'heure et le rayonnement
  portent déjà l'essentiel du signal, et la température s'y ajoute de façon variable.
- Au-delà de 32 °C, la contribution reste modérée (+200 à +800 kW) : avec seulement janvier-juin à
  l'entraînement, le modèle a vu très peu de journées aussi chaudes et ne sait pas extrapoler
  (un modèle à arbres reste plat au-delà des valeurs connues).

Images : `reports/shap_pic.png` (cascade du pic), `reports/shap_global.png` (beeswarm),
`reports/shap_temperature.png` (dépendance). Résultats : `reports/shap.json`.

## Partie 4 (suite) — Node-RED (TP 7) : commandes low-code

Comme au TP 5 (FLAML retenu parmi FLAML, Orange et KNIME), le TP 7 associait Prefect et Node-RED :
Prefect orchestre le réentraînement, Node-RED apporte des commandes sans code pour un profil
métier. Flux `nodered/flows_tetouan.json` (versionné, importé dans Node-RED), onglet
« Tetouan Power », 3 chaînes :

| Chaîne | Nœuds | Rôle |
|---|---|---|
| 1 | bouton « Reentrainer le modele » → POST API Prefect (`/api/deployments/c1af317d…/create_flow_run`) → résumé → debug | lancer le réentraînement sans terminal ni interface Prefect |
| 2 | bouton « Etat de la derive » → lecture de `reports/drift_prod.json` → JSON → résumé → debug | afficher le verdict d'Evidently en une phrase |
| 3 | toutes les 30 s → GET `/health` de l'API dans Kubernetes → « Service pret ? » ; nœud catch → horodatage → debug + `reports/alertes_api.log` | surveiller le service et journaliser les pannes |

Les anciens onglets du TP 7 (« Réentraîner d'un clic », « Surveiller le modèle », qui surveillait le
modèle FLAML du TP 6, éteint) ont été désactivés : ils produisaient des alertes sans rapport avec le
projet.

Résultats (boutons déclenchés par l'API de Node-RED, `POST /inject/<id>`, équivalent au clic) :

```
chaine 3 (surveillance)  : statut "ok" sous le noeud "API disponible" toutes les 30 s
chaine 2 (derive)        : Derive (prod) : 5 variables meteo sur 5, REENTRAINEMENT CONSEILLE ; temperature score 1.94
chaine 1 (reentrainer)   : run Prefect 'elfish-turkey' cree par Node-RED, execute par le worker :
   validation : 46 controles, 0 echec(s)
   foret : MAE 3853.7 kW < baseline 4431.8 kW et MAPE 10.58 % <= 11.0 % : modele accepte
   NOTIFICATION equipe : modele foret en production, MAE test 3853.7 kW, MAPE 10.58 %
   Finished in state Completed()   (17:19:54 -> 17:22:30)
```

**Nouvel essai avec la version 3 (8 décembre 2026).** Le message de la chaîne 2 était encore celui de la
version 1 (« variables météo », « temperature ») : il a été réécrit pour les variables de consommation (une seule
ligne de `nodered/flows_tetouan.json`). Les trois chaînes ont été retestées :

```
chaine 2 (derive)        : Derive (prod) : 5 variables sur 5, REENTRAINEMENT CONSEILLE ;
                           consommation habituelle (niveau) : score 0.99 pour un seuil de 0.1
chaine 1 (reentrainer)   : Reentrainement acrid-mongoose cree, etat : Scheduled
                           (aucun worker : execution annulee ensuite, modele inchange)
chaine 3 (surveillance)  : rien sur le port 8082 -> une alerte datee toutes les 30 s ; API sur 8082 -> aucune alerte
```

![Node-RED avec la version 3](../images_report/nodered_v3.png)

**Bogue découvert grâce à ce test et corrigé** : le réentraînement hebdomadaire avait promu la
**version 5, qui était l'ancien modèle janvier-mai** (même run que la version 3). Cause :
`register.py` choisissait la plus petite MAE parmi **tous** les runs, alors que les anciens runs
étaient évalués sur juin (3 504 kW) et les nouveaux sur juillet (3 854 kW) ; comparer des erreurs
mesurées sur des périodes différentes n'a pas de sens (même piège que celui évité par la règle
champion / challenger du flux de dérive). Corrections :
- `flows/retrain.py` enregistre **exactement le run qui vient d'être entraîné et contrôlé** ;
- `src/register.py`, utilisé seul, ne compare plus que les runs évalués sur la même période de test
  que la fenêtre actuelle.

Nouveau clic sur le bouton après correction :

```
run Prefect 'crazy-bear' : Completed
production -> v6 : foret, train_end=2017-07-01, test_end=2017-08-01, MAE test (juillet)=3853.7
```

Le modèle en production est de nouveau la forêt entraînée sur janvier-juin. Leçon : un registre de
modèles doit comparer des choses comparables, et il faut tester la chaîne de bout en bout (c'est
le clic Node-RED qui a révélé le problème). L'API n'a pas été touchée : elle sert le fichier exporté
de la version 4, identique en performance à la version 6.

## Partie 8 bis — Histoire du modèle : trois versions, et pourquoi chacune

Le modèle a été changé deux fois. Chaque changement a une raison **mesurée** : une comparaison avec la méthode la plus simple, copier la consommation de la veille, ou un test dont les règles étaient fixées avant de le lancer. Les trois versions sont enregistrées dans MLflow et dans Git : on peut revenir à n'importe laquelle.

| Version | Ce qu'elle fait | Résultat mesuré | Pourquoi l'améliorer ? |
| --- | --- | --- | --- |
| **1 – Premier modèle** (TP) | Forêt aléatoire, zone 1 seulement. Entrées : l'heure, le jour et la météo. | 9,8 % d'erreur en juin, 10,7 % en juillet, 12,2 % en août. | Copier la veille faisait 4,4 % en juillet et 3,7 % en août : notre modèle était **deux à trois fois moins bon** que la méthode la plus simple. |
| **2 – Partir de la veille** | Arbres extrêmement aléatoires, 3 zones et la ville. Part de la consommation d'hier et prévoit l'écart, avec les 7 derniers jours. Météo retirée. | Septembre à décembre : 2,7 / 3,5 / 5,4 % (zones 1 / 2 / 3). Mieux que la copie, prouvé en zones 1 et 2. | Quatre points faibles mesurés : zone 3 égale à la copie ; jours fériés à 7,3 % ; marge trop étroite en zone 3 (77 % au lieu de 90 %) ; aucune prévision si les mesures d'hier manquent. |
| **3 – Calendrier, plus de données, secours** | Même méthode, plus le calendrier marocain (fériés, Ramadan) et les mesures de Laâyoune et Boujdour. Modèle de secours depuis avant-hier. MLflow version 4. | 2,7 / 3,3 / 5,2 % (moyenne 3,88 → 3,71 %). Fériés 6,4 %. Marge zone 3 : 88 %. Prévision même sans les mesures d'hier. | Reste à faire : juillet un peu moins bon (3,70 % contre 3,48 %), ville jamais vue moins bien prévue, zone 3 encore difficile, prévision à plusieurs jours pas encore affichée. |

**Pourquoi la version 2 ?** Un modèle qui perd contre « copier la veille » ne sert à rien à un opérateur. La consommation d'hier contient déjà presque tout : la saison, le temps qu'il fait, la croissance de la ville. Nous avons donc changé de question : au lieu de prévoir la consommation à partir de la météo, le modèle prévoit **de combien la journée va s'écarter de la veille**. Nous avons comparé 15 méthodes et gardé la meilleure (partie 9 et « Pourquoi ce modèle ? »). La météo, testée à nouveau, n'apportait plus rien : elle a été retirée.

**Pourquoi la version 3 ?** La version 2 battait la copie, mais ses points faibles étaient mesurés. Avant de toucher au modèle, nous avons écrit les règles, puis essayé six améliorations (section « Version 3 : six améliorations testées »). Seules celles qui faisaient mieux à Tétouan, sans rendre aucune zone pire, ont été gardées : le calendrier marocain (les jours fériés ne ressemblent pas aux autres jours), plus de données (Tétouan n'a qu'une année, Laâyoune et Boujdour en ajoutent), et le modèle de secours (les mesures arrivent parfois en retard). La météo parfaite et un modèle séparé pour la zone 3 n'apportaient rien : ils n'ont pas été gardés.

**Ce qui n'a pas changé.** La chaîne MLOps est la même pour les trois versions : DVC pour les données, MLflow pour les essais et le registre, Prefect pour le réentraînement, Evidently pour la dérive, SHAP pour les explications, FastAPI, Docker et Kubernetes pour le service. C'est ce qui a permis de changer de modèle deux fois sans tout reconstruire.

## Partie 9 — Version 2 : un modèle plus fort pour un vrai produit

### Pourquoi un nouveau modèle ?

La première version prévoyait la zone 1 à partir de l'heure et de la météo. Nous l'avons comparée à la méthode la plus simple possible : **copier la consommation de la veille**. La copie gagnait largement : 4,4 % d'erreur en juillet et 3,7 % en août, contre 10,7 % et 12,2 % pour notre modèle. Nous l'avons donc remplacé.

### Comment fonctionne le nouveau modèle

La prévision part de la consommation de la veille à la même heure. Un seul modèle (arbres extrêmement aléatoires), commun aux trois zones, prévoit **de combien la journée va s'en écarter**. Il utilise les 7 derniers jours, l'heure et le jour de la semaine. La météo n'est plus utilisée : une fois la veille connue, elle n'apportait aucun gain.

Nous avons comparé 15 méthodes (`src/comparer.py`) et choisi la meilleure sur avril à juin. Les mois de septembre à décembre 2017, jamais utilisés par le projet, ont ensuite servi de contrôle. Erreur moyenne sur ces mois :

| Zone | Ancien modèle | Copier la veille | Nouveau modèle |
| --- | --- | --- | --- |
| Zone 1 | 10,4 % | 3,8 % | **2,7 %** |
| Zone 2 | 15,6 % | 6,0 % | **3,6 %** |
| Zone 3 | 45,8 % | 5,5 % | 5,5 % |

**Limite** : en zone 3, le modèle fait seulement aussi bien que la copie de la veille, et moins bien en août (5,3 % contre 4,0 %). La page « Modèle » du site l'affiche.

### Correction en cours de journée

À minuit, le modèle prévoit toute la journée. Ensuite, chaque nouvelle mesure corrige la suite : l'erreur de la dernière heure est ajoutée aux heures suivantes, de moins en moins fort. À 14 h, l'erreur sur l'heure suivante passe ainsi de 4,5 % à 1,8 %.

### Marge d'erreur

La marge affichée contient 90 % des erreurs de juillet, heure par heure. Vérifiée sur d'autres mois, elle contient la consommation réelle de la ville 85 % du temps en août et 94 % de septembre à décembre. Pour la zone 3, seulement 73 % et 76 %. **Version 3** : la marge est calculée sur juillet et août ; de septembre à décembre, elle contient 93 %, 91 % et 88 % des mesures des zones 1, 2 et 3.

### Jours fériés

Un jour férié peut être traité comme un dimanche. Sur 6 jours fériés de 2017, cela réduit l'erreur 5 fois. Exemple : le 1er mai, de 7,5 % à 3,6 %. **Version 3** : le modèle connaît le calendrier marocain (jours fériés, Ramadan) ; il n'est plus nécessaire de le lui dire.

### Un client peut utiliser ses propres données

L'API garde les mesures dans une base (`api/mesures.py`). Au départ, elle contient une démonstration : juillet et août 2017. Un client envoie ensuite ses mesures avec `POST /v2/mesures`, ou avec la page « Données » du site. Après 7 jours de mesures, les prévisions portent sur la journée en cours. Nous l'avons essayé avec un réseau fictif 5 fois plus petit, mesuré toutes les heures jusqu'au 4 décembre 2026.

**Important** : la précision n'a pas été mesurée sur de vraies données récentes. Pour un nouveau client, il faut la vérifier pendant quelques semaines, puis réentraîner le modèle sur ses données.

### Déploiement

L'image Docker `tetouan-power:2.0` est déployée sur Kubernetes ; depuis la version 3, c'est `tetouan-power:3.0`. Les deux répliques partagent un volume : une mesure reçue par l'une est lue par l'autre (vérifié). Avec plusieurs serveurs, il faudrait une base PostgreSQL.

### Trois tests pour vérifier le modèle

Pour vérifier le modèle, nous avons écrit trois tests (`src/verifier_modele.py`). Chacun compare le modèle en service à la copie de la veille, sur des données qu'il n'a jamais vues. Les règles de réussite ont été fixées **avant** de lancer les tests. Pour les relancer : `python src/verifier_modele.py` (une minute). Les chiffres ci-dessous sont ceux du modèle en service, la version 3 (section suivante).

**Test 1 – Tétouan, septembre à décembre 2017.** Réussi si le modèle fait mieux dans au moins 2 zones sur 3. Résultat : **réussi**, 3 zones sur 3. La dernière colonne dit quelle part des mesures tombe dans la marge affichée, prévue pour 90 %.

| Zone | Notre modèle | Copier la veille | Dans la marge à 90 % |
| --- | --- | --- | --- |
| Zone 1 | 2,7 % | 3,8 % | 93 % |
| Zone 2 | 3,3 % | 6,0 % | 91 % |
| Zone 3 | 5,2 % | 5,5 % | 88 % |

<img src="verif_1_mois.png" width="700">

Test 1. Erreur moyenne de chaque méthode par zone, de septembre à décembre 2017, des mois jamais utilisés pour apprendre. Plus la barre est courte, meilleure est la prévision. Le modèle (vert) gagne dans les trois zones, de peu en zone 3.

**Test 2 – Le pic de chaque journée.** Mêmes mois, 121 journées par zone. Réussi si le niveau du pic est plus juste dans au moins 2 zones sur 3. Résultat : **réussi**, 3 zones sur 3. Le modèle trouve aussi plus souvent l'heure du pic à une heure près.

| Zone | Niveau : modèle | Niveau : copier la veille | Heure à 1 h près : modèle | Heure : copier la veille |
| --- | --- | --- | --- | --- |
| Zone 1 | 2,3 % | 2,7 % | 90 % | 84 % |
| Zone 2 | 2,9 % | 4,5 % | 86 % | 74 % |
| Zone 3 | 3,7 % | 3,9 % | 74 % | 71 % |

<img src="verif_2_pic.png" width="700">

Test 2. Erreur moyenne sur le niveau du pic de chaque journée, de septembre à décembre 2017. Le pic est ce que l'opérateur veut connaître en premier. Le modèle est plus juste dans les trois zones.

**Test 3 – Trois autres villes du Maroc.** Laâyoune, Boujdour et Foum El Oued : 15 zones mesurées toutes les 10 minutes, de septembre 2022 à mai 2024 ([UCI, jeu 1158](https://archive.ics.uci.edu/dataset/1158), publié en 2025). Depuis la version 3, Laâyoune et Boujdour servent aussi à l'apprentissage, jusqu'à août 2023 : elles ne sont donc testées que de septembre 2023 à mai 2024 (zones marquées d'une étoile). Foum El Oued, jamais vue, est testée sur toute la période. Les journées avec une coupure de compteur sont écartées, pour les deux méthodes. Réussi si le modèle fait mieux dans au moins 8 zones sur 15. Résultat : **réussi**, 11 zones sur 15 : les 8 zones de Laâyoune et Boujdour, mais seulement 3 zones sur 7 à Foum El Oued.

<img src="verif_3_villes.png" width="700">

Test 3. Erreur moyenne dans les 15 zones de Laâyoune, Boujdour et Foum El Oued. Étoile : ville apprise jusqu'à août 2023, testée ensuite. Le modèle gagne nettement dans les villes qu'il a apprises. À Foum El Oued, qu'il n'a jamais vue, il fait à peu près comme la copie de la veille, et les erreurs restent fortes pour les deux méthodes (jusqu'à 36 %).

#### Est-ce du hasard ?

Une moyenne peut être gagnée par chance. Le script compare donc les deux méthodes **jour par jour** et donne, pour chaque zone, trois chiffres : la part des journées gagnées par le modèle ; la probabilité de gagner autant de journées si les deux méthodes étaient égales (test du signe) ; et l'intervalle où se trouve le gain moyen avec 95 % de confiance. Pour cet intervalle, des semaines entières sont tirées 2 000 fois au hasard (bootstrap), car deux jours qui se suivent se ressemblent. Si tout l'intervalle est au-dessus de 0, le gain est prouvé.

| Test | Gain prouvé | Pas de conclusion | Perte prouvée |
| --- | --- | --- | --- |
| 1 – Tétouan, septembre à décembre | 2 zones sur 3 | zone 3 | aucune |
| 2 – Niveau du pic | 2 zones sur 3 | zone 3 | aucune |
| 3 – Autres villes | 10 zones sur 15 | 5 zones | aucune |

En zones 1 et 2 de Tétouan, le gain est net : en zone 1, le modèle gagne 69 % des journées, et son erreur est plus petite de 0,86 à 1,21 point avec 95 % de confiance. En zone 3, il gagne 69 % des journées, mais son gain moyen n'est pas prouvé (entre −0,75 et +1,02 point) : il gagne souvent de peu et perd parfois de beaucoup.

**Ce que montrent ces tests.** Le modèle fait mieux que la méthode simple à Tétouan, et dans les villes dont il a appris les mesures. Dans une ville jamais vue, il ne fait pas mieux que la copie de la veille : pour un nouveau client, il faut le réentraîner sur ses données.

### Version 3 : six améliorations testées

Avant de changer le modèle, nous avons essayé six améliorations (`src/essai_ameliorations.py`), chacune comparée au modèle en service. Les règles ont été écrites et enregistrées dans Git **avant** de lancer l'essai. Chaque candidat a les mêmes réglages que le modèle en service, apprend sur janvier à juin 2017 et est jugé sur septembre à décembre 2017. Tétouan décide : une amélioration est gardée si l'erreur moyenne des trois zones baisse et si aucune zone n'est prouvée pire.

| Amélioration | Résultat (septembre à décembre 2017) | Décision |
| --- | --- | --- |
| A – Calendrier marocain (fériés, Ramadan) | erreur 3,88 → 3,80 % ; jours fériés et lendemains 7,3 → 6,4 % ; gain non prouvé seul | gardée |
| B – Plus de données : Laâyoune et Boujdour jusqu'à août 2023 | erreur 3,88 → 3,80 % ; gain prouvé en zone 3 | gardée |
| C – Plusieurs jours à l'avance | J+2 à J+6 font mieux que les méthodes simples ; J+7 non | validée, pas encore dans l'application |
| D – Les mesures d'hier manquent | modèle J+2 : 3,2 / 4,4 / 6,3 % contre 4,6 / 7,8 / 6,7 % en copiant le dernier jour connu | gardée, en service |
| E – Un modèle pour la zone 3 | 5,4 → 5,2 %, non prouvé ; rien de plus que A + B | non retenue |
| F – Météo parfaite (mesurée le jour même) | aucun gain dans aucune zone | la météo n'apporte rien |

**La météo n'apporte rien.** Même parfaite, c'est-à-dire mesurée le jour même, elle n'améliore pas la prévision : la consommation de la veille contient déjà l'effet du temps qu'il fait. Payer un service de prévisions météo ne servirait donc pas ce modèle.

**La combinaison A + B** fait mieux que chaque amélioration seule : 3,71 % d'erreur moyenne contre 3,88 %. Le gain est prouvé à 95 % en zone 2 (+0,06 à +0,63 point) et en zone 3 (+0,01 à +0,49 point) ; la zone 1 reste égale. C'est le modèle mis en service.

### Ce qui a été mis en service

Le modèle passe par toute la chaîne MLOps, comme les précédents :

- `src/variables.py` ajoute les quatre variables du calendrier (`src/calendrier.py`, dates de 2017 et de 2022 à 2027) ;
- `src/prepare.py` ajoute Laâyoune et Boujdour à l'apprentissage. La validation (`src/validate.py`, 69 contrôles) a refusé une première fois les données : 53 lignes avaient des écarts absurdes, jusqu'à 4 fois la consommation habituelle (compteur défaillant). Les 11 journées concernées sont maintenant retirées ;
- `src/train.py` apprend aussi un modèle de secours, qui part d'avant-hier ; l'API s'en sert quand les mesures d'hier ne sont pas arrivées. Le site et l'application l'indiquent alors à l'opérateur ;
- le modèle est enregistré dans MLflow (version 4) avec l'alias « production » ; les versions précédentes restent disponibles ;
- la marge affichée est maintenant calculée sur juillet et août, et non plus sur juillet seul ;
- l'image Docker `tetouan-power:3.0` est déployée sur Kubernetes ; 22 tests de l'API et 10 tests du site réussissent.

<img src="../images_report/model_registry.png" width="700">

Registre MLflow. La version 4 (version 3 du produit) porte l'alias « production ». Les versions 1 à 3 restent enregistrées : on peut revenir en arrière à tout moment.

<img src="../images_report/mlflow_runs_v4.png" width="700">

Expérience MLflow. Les quatre essais du haut sont ceux de la version 3 : la copie de la veille, les arbres extrêmement aléatoires (retenus), FLAML et le modèle de secours `secours_j2`.

### Avant et après, honnêtement

| Critère | Version 2 | Version 3 |
| --- | --- | --- |
| Erreur, septembre à décembre (zones 1 / 2 / 3) | 2,7 / 3,5 / 5,4 % | **2,7 / 3,3 / 5,2 %** |
| Erreur en juillet | **3,48 %** | 3,70 % |
| Erreur en août | 3,98 % | **3,87 %** |
| Niveau du pic (zones 1 / 2 / 3) | **2,1** / 3,1 / 3,8 % | 2,3 / **2,9** / **3,7** % |
| Heure du pic à 1 h près (zones 1 / 2 / 3) | **93** / 86 / 74 % | 90 / 86 / 74 % |
| Mesures dans la marge à 90 % (zones 1 / 2 / 3) | 95 / 91 / 77 % | 93 / 91 / **88 %** |
| Foum El Oued, jamais vue : zones mieux prévues que la copie | **6 sur 7** | 3 sur 7 |
| Mesures d'hier absentes | pas de prévision | **prévision depuis avant-hier** |
| Jours fériés et Ramadan | à cocher à la main | **connus du modèle** |

La version 3 est meilleure là où nos règles l'exigeaient : Tétouan, de septembre à décembre. Elle est aussi plus solide (veille manquante, calendrier, marge juste). Mais elle n'est pas meilleure partout : juillet, le pic de la zone 1 et surtout Foum El Oued, la ville jamais vue, sont moins bien prévus. En apprenant Laâyoune et Boujdour, le modèle a pris leurs habitudes. Pour une nouvelle ville, le réentraînement sur ses propres mesures reste indispensable.

## Partie 10 — Applications web et mobile (TP 11)

Côté Django, l'application `previsions` contient le modèle, les formulaires, les vues et les gabarits ; `supervision` affiche la qualité du modèle ; `mesures` importe les données du client. Seul `previsions/services.py` appelle l'API, et la clé reste sur le serveur. L'administration garde l'apparence standard de Django. Côté mobile, les écrans (`src/app`), les composants (`src/components`) et les appels à l'API (`src/services`) sont séparés.

Sans données récentes, la page « Aujourd'hui » rejoue le même jour du mois d'août 2017, et l'indique à l'utilisateur. La route `POST /v2/journee` renvoie les 144 points d'une journée.

### Le site web (Django)

<img src="../images_report/web_connexion.png" width="800">

Page de connexion. Sans compte Django, aucune page du site n'est accessible. Le relief du bas est la vraie courbe de consommation du 24 août 2017, et l'étoile marque son pic.

<img src="../images_report/web_aujourdhui.png" width="800">

Page « Aujourd'hui ». Le titre donne la réponse : pic prévu à 20 h 10, à 123 991 kW pour toute la ville. La courbe verte est la prévision, la zone claire la marge d'erreur habituelle et la courbe noire la consommation mesurée jusqu'à l'heure actuelle (trait vertical). On choisit la zone et la journée en haut à droite. En bas : le pic, le creux et l'énergie, puis le pic de chaque zone.

<img src="../images_report/web_simulateur.png" width="800">

Page « Simulateur ». Ici, la case « jour férié » est cochée pour le 24 août 2017 : le pic passe à 116 348 kW à 19 h 50, soit 4 114 kW de moins qu'une journée normale. Le modèle connaît le calendrier marocain : les vrais jours fériés sont pris en compte sans cocher la case. Le curseur augmente ou baisse la consommation de la veille. La courbe verte suit les hypothèses, la noire est la journée normale. Le scénario peut être enregistré.

<img src="../images_report/web_historique.png" width="800">

Page « Historique ». Chaque ligne est une prévision enregistrée : zone, journée, hypothèse, pic prévu, auteur, date et référence de la requête dans l'API. On peut filtrer la liste, l'exporter en CSV et rouvrir une prévision. Les deux lignes du bas datent de l'ancien modèle.

<img src="../images_report/web_modele.png" width="800">

Page « Modèle ». Le modèle en service (version 4 dans MLflow) fait 3,7 % d'erreur en juillet, contre 4,6 % pour la copie de la veille. Le deuxième tableau détaille août zone par zone, y compris la zone 3, où la copie reste meilleure (5,6 % contre 4,0 %). En bas : la dérive des données et l'influence de chaque famille de variables (les jours précédents comptent pour 53 %).

<img src="../images_report/web_donnees.png" width="800">

Page « Données », réservée à l'équipe. Le client dépose un fichier CSV de ses mesures ; le format attendu est montré à droite. Une erreur dans le fichier est expliquée avec le numéro de la ligne, et rien n'est envoyé.

<img src="../images_report/web_admin.png" width="800">

Administration Django, avec son apparence standard. L'administrateur gère les utilisateurs et retrouve les prévisions enregistrées, avec recherche et filtres par zone, version du modèle ou journée.

### L'application mobile (React Native, Expo)

<img src="../images_report/mobile_aujourdhui.png" width="300">

Écran « Aujourd'hui ». Il donne l'heure et le niveau du prochain pic, la courbe de la journée et les prochaines heures, pour la ville ou pour une zone. En glissant le doigt sur la courbe, on lit chaque heure.

<img src="../images_report/mobile_prevoir.png" width="300">

Écran « Simuler ». Avec une veille plus forte de 15 %, le pic du 6 août passe à 137 587 kW, soit 12 992 kW de plus que la normale. L'interrupteur « Jour férié » indique au modèle que la journée est fériée.

### Tests

API : 22 tests réussis. Site : 10 tests réussis. Site et application mobile : parcours complet dans un navigateur, sans erreur. L'application mobile a été testée à la taille d'un téléphone (390 x 844).

## Partie 11 — Choix techniques et limites

### Pourquoi ce modèle ?

Nous avons comparé 15 méthodes sur les mêmes données et choisi celle qui se trompait le moins d'avril à juin. Voici les principales (erreur moyenne des trois zones) :

| Méthode | Avril à juin (choix) | Septembre à décembre (contrôle) |
| --- | --- | --- |
| Ancien modèle (heure et météo) | 8,9 % | 23,9 % |
| Copier la veille | 5,2 % | 5,1 % |
| Modèle linéaire | 4,1 % | 4,4 % |
| Forêt aléatoire | 3,8 % | 4,0 % |
| LightGBM | 3,7 % | 3,9 % |
| **Arbres extrêmement aléatoires (retenu)** | **3,6 %** | **3,9 %** |

LightGBM est presque aussi bon : l'écart est trop petit pour en faire un gagnant clair. Nous avons gardé les arbres extrêmement aléatoires car ils étaient premiers sur la période de choix, s'entraînent en 3 secondes, n'ont pas besoin de carte graphique et s'expliquent avec SHAP. Nous n'avons pas essayé de réseau de neurones : avec une seule année de données, il aurait peu d'exemples pour apprendre.

### Pourquoi ces outils ?

| Outil | Pourquoi nous l'avons choisi | Autre choix possible |
| --- | --- | --- |
| Git et DVC | Git garde l'historique du code, DVC celui des données, sans alourdir Git. | Git LFS |
| MLflow | Garde chaque essai et chaque version du modèle. Gratuit, il fonctionne sur notre machine. | Weights & Biases |
| FLAML | Cherche automatiquement un bon modèle, dans un script que l'on peut relancer. | Orange, KNIME (à la souris) |
| Prefect | Automatise le réentraînement avec du simple Python, et fonctionne sous Windows. | Airflow (pas prévu pour Windows) |
| Node-RED | Donne des boutons à une personne qui ne programme pas. | Un script à lancer |
| Evidently | Détecte la dérive des données et produit un rapport lisible. | Tests statistiques à écrire |
| SHAP | Décompose chaque prévision exactement, et vite avec des arbres. | LIME (approximatif) |
| FastAPI | Vérifie les données reçues et crée sa documentation tout seul. | Flask (à ajouter soi-même) |
| Docker | Le service tourne partout de la même façon. | Installation à la main |
| Kubernetes | Relance un service en panne et répartit le travail entre plusieurs copies. | Docker Compose |
| Django | Comptes, formulaires, base de données et administration sont déjà inclus. | Flask |
| React Native (Expo) | Un seul code pour Android, iPhone et navigateur. | Flutter |
| SQLite | Aucun serveur à installer : suffisant pour une démonstration. | PostgreSQL (pour la vente) |

### Les limites, et pourquoi elles existent

| Limite | Pourquoi | Comment l'améliorer |
| --- | --- | --- |
| Zone 3 : à peine mieux que copier la veille | Sa consommation change beaucoup plus que les autres : 28 200 kW en moyenne en juillet, 11 000 kW en décembre. Aucune des six améliorations ne règle ce point. | Plusieurs années de données, réentraînement fréquent |
| Un seul jour à l'avance dans l'application | Les modèles de J+2 à J+6 sont validés (section « Six améliorations »), mais pas encore affichés. | Un écran « Semaine » |
| Un trou au milieu de la semaine bloque la prévision | Le modèle de secours couvre seulement l'absence des mesures d'hier. | Combler les trous courts, importer les mesures automatiquement |
| Précision inconnue en 2026 | Nous n'avons pas trouvé de données publiques de Tétouan après 2017. | Données du distributeur |
| Fêtes encore difficiles | Le calendrier aide (7,3 → 6,4 % sur les jours fériés et leurs lendemains), mais Tétouan n'a qu'une année : chaque fête n'y apparaît qu'une fois. | Plusieurs années de Tétouan |
| Calendrier à tenir à jour | Les fêtes religieuses suivent la lune : leurs dates changent chaque année. 2025 à 2027 sont saisies, à confirmer. | Mettre à jour `src/calendrier.py` chaque année (10 minutes) |
| Pics exceptionnels sous-estimés | Rien ne les annonce la veille. Le 24 juillet, en zone 1 : 47 887 kW prévus, 51 540 kW mesurés. | La correction en direct aide pendant la journée |
| Juillet moins bien prévu qu'avec la version 2 | 3,70 % contre 3,48 % : en apprenant d'autres villes, le modèle a changé d'habitudes. | Le flux de dérive réentraîne quand les données changent |
| Ville jamais vue : pas mieux que la copie | À Foum El Oued, 3 zones sur 7 seulement ; la version 2 en gagnait 6. | Réentraîner sur les données du client |
| Marge un peu étroite en zone 3 | Corrigée en partie : 88 % des mesures dedans au lieu de 77 %, pour 90 % prévus. | La recalculer chaque mois |
| Mobile sans connexion par utilisateur | La clé de l'API est dans l'application et peut être extraite. | Comptes utilisateurs avant une vente |
| Autres villes : erreur forte | Dans certaines zones, l'erreur dépasse 30 %, pour le modèle comme pour la copie de la veille. | Réentraîner sur les données du client |

## Partie 12 — Questions et réponses

### Peut-on prévoir la consommation de 2026 ou 2027 ?

Oui, un jour à l'avance, si l'on importe les mesures des 7 derniers jours. Le modèle part de ces mesures, donc il suit la croissance de la ville. Il ne peut pas prévoir aujourd'hui une journée de 2027. Sa précision en 2026 reste à mesurer sur de vraies données : celles que nous avons s'arrêtent en 2017. Le calendrier marocain de 2025 à 2027 est déjà saisi, et le flux de dérive réentraîne le modèle quand les nouvelles mesures changent.

### Et pour 2024 et 2025 ?

La réponse est la même : il faut les mesures des 7 jours qui précèdent la journée.

### Ces données existent-elles ?

| Données | Disponibles ? | Détail |
| --- | --- | --- |
| Tétouan, 2017 | Oui | [Jeu de données UCI](https://archive.ics.uci.edu/dataset/849/power+consumption+of+tetouan+city) utilisé dans ce projet |
| Tétouan, après 2017 | Non trouvées | À demander au distributeur d'électricité |
| Autres villes du Maroc | Oui | [Laâyoune, Boujdour, Foum Eloued, Marrakech](https://archive.ics.uci.edu/dataset/1158) |

Inventer des données de 2026 pour entraîner le modèle n'aurait aucun sens.

### Est-il utile d'ajouter la météo récente ?

Non. Nous l'avions d'abord ajoutée (bouton « Météo actuelle »), puis nous avons mesuré son effet : une fois la consommation de la veille connue, la météo n'améliore pas la prévision. Le bouton a été retiré. Nous l'avons vérifié une seconde fois avec la météo mesurée le jour même, comme si la prévision météo était parfaite : aucun gain dans aucune zone.

### Pourquoi le premier modèle ne prévoyait-il qu'une seule zone ?

C'était un choix de départ, pour construire la chaîne simplement. La version 2 prévoit les trois zones et le total de la ville.

### Comment savoir que le modèle est bon et qu'il sert à quelque chose ?

En le comparant à la copie de la veille, sur des mois qu'il n'a jamais vus, avec trois tests dont les règles sont fixées à l'avance. De septembre à décembre, la version 3 se trompe de 2,7 %, 3,3 % et 5,2 % selon la zone, contre 3,8 %, 6,0 % et 5,5 % pour la copie : nettement mieux en zones 1 et 2, à peine mieux en zone 3. Il sert à connaître à l'avance l'heure et le niveau du pic.

## Partie 13 — Démonstration pas à pas

1. **Avant de commencer (7 minutes).** Dans trois terminaux, depuis `tetouan-power` (environnement activé) : `mlflow server --host 127.0.0.1 --port 5000 --workers 1`, puis `prefect server start`, puis `python flows/drift_retrain.py`. La boucle dérive → réentraînement tourne pendant la présentation.
2. **Démarrer l'application.** Double-cliquer sur `demarrer.bat` : trois fenêtres s'ouvrent (API sur 8010, site sur 8090, application mobile sur 8083).
3. **Se connecter.** Ouvrir http://localhost:8090 et se connecter (identifiant `admin`). Sans compte, aucune page n'est accessible.
4. **Page « Aujourd'hui ».** Le titre donne la réponse : l'heure et le niveau du pic. La courbe verte est la prévision, la zone claire la marge, la courbe noire la mesure. En haut à droite : choisir la zone et la journée ; « En direct » montre la correction au fil de la journée.
5. **Page « Simulateur ».** Choisir le 24 août 2017, cocher « jour férié » : le pic baisse de 4 114 kW. Le curseur augmente la consommation de la veille : le pic monte.
6. **Page « Historique ».** Les prévisions enregistrées, exportables en CSV.
7. **Page « Modèle ».** L'erreur du modèle comparée à la copie de la veille, la dérive des données et ce qui fait changer la prévision (les jours précédents : 53 % ; le calendrier marocain : 3 %).
8. **Page « Données ».** Un client importe ses propres mesures (fichier CSV) ; après 7 jours, les prévisions portent sur ses données.
9. **Administration.** http://localhost:8090/admin : l'administration standard de Django (utilisateurs, prévisions enregistrées).
10. **Application mobile.** Ouvrir http://localhost:8083 (ou scanner le QR code avec Expo Go). Onglet « Aujourd'hui » : le pic prévu. Onglet « Simuler » : appuyer trois fois sur « + » (+15 %), puis « Calculer la prévision ».
11. **MLflow.** http://127.0.0.1:5000 : « Models » → `tetouan-power` → la version 4 porte l'alias « production ». « Experiments » : les essais, dont le modèle de secours `secours_j2`.
12. **Prefect.** http://127.0.0.1:4200 : le flux `reentrainement-sur-derive` lancé au début, avec ses tâches (dérive, nouvelle fenêtre, challenger, comparaison, promotion).
13. **Node-RED.** `node-red`, puis http://localhost:1880, onglet « Tetouan Power » : le bouton « Etat de la derive » affiche le verdict d'Evidently ; « ok » sous la surveillance si l'API répond sur le port 8082 (`kubectl port-forward service/tetouan-api 8082:80`).
14. **Bonus : la date d'aujourd'hui.** `demo_2026.bat` sauvegarde la base de l'API et écrit un fichier de **mesures de test** (Tétouan 2017 décalé d'un nombre entier de semaines jusqu'à maintenant). L'importer sur la page « Données » : « Aujourd'hui » montre la date du jour. Ce n'est pas une mesure de la précision en 2026. Ensuite : `demo_2026.bat restaurer`.
15. **Preuve du modèle.** Dans un terminal : `python src/verifier_modele.py` (1 minute) : les trois tests réussissent.
16. **Après la démonstration.** `reinitialiser_demo.bat` remet la version 4 en production et les paramètres d'origine.
