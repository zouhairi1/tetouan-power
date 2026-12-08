# Tétouan Power — contexte complet du projet

Ce fichier résume tout ce qu'il faut savoir pour reprendre le projet : l'objectif, le modèle, les résultats,
la chaîne MLOps, les fichiers, les serveurs, l'état actuel, les pièges connus et ce qui reste à faire.
Les détails sont dans le rapport (`reports/latex/rapport_tetouan_power.pdf`) et le guide de présentation
(`presentation/guide_presentation.pdf`).

État au 6 décembre 2026. Présentation : **jeudi 10 décembre 2026**. Mercredi 9 : répétition seulement.

---

## 1. Le projet en une phrase

Prévoir, la veille, **l'heure et le niveau du pic** de consommation électrique de Tétouan, toutes les
10 minutes, pour chaque zone (1, 2, 3) et pour la ville, avec une marge d'erreur, grâce à une chaîne
MLOps complète (projet de fin de module MLOps, conçu comme un vrai produit vendable).

- **Entrée** : la consommation des 7 derniers jours.
- **Sortie** : 144 points par jour et par zone (kW), la ville = somme des 3 zones, plus une marge à 90 %.
- **Utilisateur** : l'opérateur du réseau (site web Django, application mobile Expo).

## 2. Les données

| Source | Contenu | Usage |
|---|---|---|
| UCI 849, Tétouan 2017 (Université Abdelmalek Essaadi) | 52 416 mesures, toutes les 10 min, 3 zones, 0 manquante | apprentissage et tests |
| UCI 1158, Laâyoune et Boujdour (2022–2024) | zones en ampères (sans importance : le modèle travaille en proportions) | apprentissage jusqu'au 2023-09-01, test ensuite |
| UCI 1158, Foum El Oued | jamais vue par le modèle | test seulement |
| `src/calendrier.py` | jours fériés, Ramadan 2017 et 2022–2027 (2025–2027 : dates prévues, à confirmer) | 4 variables du modèle |

Découpage **dans l'ordre du temps** (`params.yaml`, section `prepare`) :

| Période | Rôle |
|---|---|
| janvier – juin 2017 (+ Laâyoune, Boujdour avant 2023-09-01) | apprentissage |
| juillet 2017 | test (choix du modèle) |
| août 2017 | production simulée (dérive de l'été) |
| septembre – décembre 2017 | contrôle final, jamais utilisé avant les tests |

La validation a retiré 11 journées absurdes des nouvelles villes (53 lignes, compteur défaillant).

## 3. Le modèle

### Principe (versions 2 et 3)
Le modèle prévoit **l'écart à la veille**, en proportion de la consommation habituelle :

```
prévision (kW) = hier à la même heure + écart prévu × consommation habituelle (moyenne des 7 derniers jours)
cible = (conso − hier) / niveau
```

### Les 15 variables (`src/variables.py`, même code pour l'entraînement et l'API)
`zone`, `hour`, `hour_sin`, `hour_cos`, `dayofweek`, `is_weekend`, `r_2j`, `r_7j`, `r_moy7`, `d_niveau`,
`d_minuit`, `ferie`, `veille_ferie`, `ramadan`, `veille_ramadan`.
Le modèle de secours utilise les mêmes sans les 4 variables du calendrier (`FEATURES_SECOURS`).

### Algorithme
Arbres extrêmement aléatoires (`ExtraTreesRegressor`) : 200 arbres, `min_samples_leaf=30`,
`max_features=0.6`, graine 42. Choisis parmi 15 méthodes (`src/comparer.py`).

### Autour du modèle
- **Marge** : quantile 90 % des erreurs par heure et par zone, calibré sur juillet + août.
- **Correction en direct** : l'erreur de la dernière heure est ajoutée à la suite, amortie (0,97 par pas de 10 min).
- **Modèle de secours** (`secours_j2`) : si les mesures d'hier manquent, prévision depuis avant-hier (horizon 2).
- L'API choisit le mode : `normal` si J-7..J-1 sont complets, `secours` si seule la veille manque.

### Histoire : trois versions

| Version | Ce qu'elle fait | Résultat | Pourquoi l'avoir changée |
|---|---|---|---|
| 1 (TP) | forêt aléatoire, zone 1, heure + météo | 9,8 % en juin, 10,7 % en juillet | copier la veille faisait 4,4 % : 2 à 3 fois mieux |
| 2 | part de la veille, prévoit l'écart, 3 zones | sept.–déc. 2,7 / 3,5 / 5,4 % | zone 3, jours fériés, marge étroite, rien si hier manque |
| 3 (en service) | + calendrier marocain, + Laâyoune et Boujdour, + modèle de secours | sept.–déc. **2,7 / 3,3 / 5,2 %** | reste : juillet, ville jamais vue, zone 3 |

Version 3 = six améliorations essayées avec des règles écrites dans Git **avant** l'essai
(`src/essai_ameliorations.py`, `reports/essai_ameliorations.json`). Tétouan décide ; les autres villes
sont informatives. A (calendrier) et B (autres villes) gardés : erreur moyenne 3,88 → 3,71 %. C (J+2 à
J+6) validé mais pas dans l'application. D (secours) gardé. E (modèle zone 3) non prouvé. F (météo
parfaite) : aucun gain.

## 4. Les preuves (`src/verifier_modele.py`, `reports/verification.json`)

Règles fixées avant les tests. Référence : copier la veille.

| Test | Règle | Résultat |
|---|---|---|
| 1 – Tétouan sept.–déc. | mieux dans 2 zones sur 3 | **réussi 3/3** : 2,7 / 3,3 / 5,2 % contre 3,8 / 6,0 / 5,5 % |
| 2 – Pic de chaque jour (121 jours) | niveau plus juste dans 2 zones sur 3 | **réussi 3/3** : 2,3 / 2,9 / 3,7 % ; heure à 1 h près 90 / 86 / 74 % des jours |
| 3 – Trois autres villes (15 zones) | mieux dans 8 zones sur 15 | **réussi 11/15** : 8/8 Laâyoune-Boujdour, 3/7 Foum El Oued |

Confiance : marge à 90 % respectée 93 / 91 / 88 % du temps ; jours gagnés 69 / 79 / 69 % ; test du
signe < 1/1000 ; bootstrap par semaines (2000 tirages, graine 42) : gain prouvé en zones 1 et 2
(+0,86 à +1,21 et +2,23 à +3,24 points), **pas en zone 3** (−0,75 à +1,02).

Version 2 contre version 3, honnêtement : juillet 3,48 → 3,70 % (pire), août 3,98 → 3,87 %, pic zone 1
légèrement pire, Foum El Oued 6/7 → 3/7 zones (pire), marge zone 3 77 → 88 % (mieux).

SHAP (200 mesures) : jours précédents 53 %, jour 20 %, zone 9 %, heure 8 %, tendance 8 %, calendrier 3 %.

## 5. La chaîne MLOps (les 6 étapes du cours)

| Étape | Outils | Ce que nous faisons |
|---|---|---|
| Données | DVC + `src/validate.py` | versionner, préparer, 69 contrôles ; un échec arrête `dvc repro` |
| Expérimentation | MLflow + FLAML | runs (baseline, extra_arbres, flaml, secours_j2), registre, alias `production` |
| Orchestration | Prefect + Node-RED | `flows/retrain.py` (lundi 6 h, règle MAPE ≤ 5 %), `flows/drift_retrain.py` (champion/challenger) |
| Packaging | Docker + Kubernetes (kind) | image `tetouan-power:3.0` (931 Mo), 2 répliques, sondes, Secret |
| Service | FastAPI + Django + Expo | API sécurisée (8 pratiques TP 10), site, mobile |
| Surveillance | Evidently + SHAP | dérive Tétouan contre Tétouan (Wasserstein, seuil 0,1) → relance Prefect |

## 6. Rôle des fichiers principaux

- `params.yaml` : tous les réglages. `dvc.yaml` / `dvc.lock` : pipeline et empreintes.
- `src/prepare.py`, `validate.py`, `variables.py`, `calendrier.py` : données et variables.
- `src/baseline.py`, `train.py`, `register.py` (`register.py <run_id>` force un run), `export_model.py` : entraînement et mise en service.
- `src/comparer.py` (15 méthodes), `essai_ameliorations.py` (6 améliorations), `verifier_modele.py` (3 tests), `explain.py` (SHAP).
- `flows/` : Prefect. `monitoring/drift.py` : Evidently. `nodered/flows_tetouan.json` : 3 commandes.
- `api/main.py` (routes, clé, débit), `api/prevision.py` (calcul d'une journée), `api/mesures.py` (base SQLite `donnees/mesures.db`).
- `models/` : `model.pkl` (97 Mo), `secours.pkl` (16,5 Mo), `model_info.json` (version, marges), `mesures_demo.csv`.
- `web/` : Django (`previsions/services.py` est le seul fichier qui appelle l'API). `mobile/` : Expo.
- `tests/test_api.py` (22 tests), `web/*/tests.py` (10 tests), `tests/charge.py`.
- `Dockerfile`, `.dockerignore`, `k8s/`. `demarrer.bat`, `reinitialiser_demo.bat`.
- `.env` : clé de l'API, **jamais dans Git**.

## 7. Serveurs et commandes

Dans chaque terminal : `cd tetouan-power` puis `.venv\Scripts\activate`.

| Serveur | Port | Démarrage |
|---|---|---|
| API | 8010 | `demarrer.bat` |
| Site Django | 8090 | `demarrer.bat` (compte administrateur `admin`) |
| Mobile Expo | 8083 | `demarrer.bat` |
| MLflow | 5000 | `mlflow server --host 127.0.0.1 --port 5000 --workers 1` |
| Prefect | 4200 | `prefect server start` ; worker : `prefect worker start --pool pool-tetouan` |
| Node-RED | 1880 | `node-red` |
| Kubernetes | 8082 (aussi surveillé par Node-RED) | Docker Desktop, puis `kubectl port-forward service/tetouan-api 8082:80` (contexte `kind-tetouan`) |

Commandes utiles :
```
python src/verifier_modele.py       # les 3 tests (1 min)
python -m pytest -q                 # 22 tests de l'API
cd web && python manage.py test     # 10 tests du site
python flows/drift_retrain.py       # démo dérive (environ 7 min, MLflow et Prefect ouverts jusqu'au bout)
reinitialiser_demo.bat              # après la démo dérive (MLflow doit être ouvert)
demo_2026.bat                       # bonus : sauvegarde la base, écrit des mesures de TEST jusqu'à maintenant
demo_2026.bat restaurer             # remet la base de démonstration (août 2017)
.venv\Scripts\dvc.exe repro         # dvc n'est pas dans le PATH
```

## 8. État actuel

- **Git** : branche de travail `nouveau-modele` (version 3, tout est commité). `master` = version 1, laissée telle quelle. `essai-ameliorations` fusionnée dans `nouveau-modele`. Pas de publication sur GitHub (décision de l'utilisateur).
- **MLflow** : `tetouan-power` alias `production` = **version 4** (run `98f87983785b422c96b143f658195a32`) ; version 5 créée par une démo dérive ; versions 1–3 = version 2 du produit. `tetouan-power-zone1` = premier modèle (version 1 du produit). Run de secours : `d98af3115ba345f79a594cea33b3dd46`.
- **Docker** : images 1.0, 2.0, 3.0 ; Kubernetes déploie la 3.0.
- **Base de l'API** (`donnees/mesures.db`) : juillet–août 2017 (démonstration). Le site rejoue le même jour du mois d'août 2017.
- **Livrables** :
  - rapport : `reports/rapport.md`, `reports/latex/rapport_tetouan_power.pdf` (43 pages) ;
  - présentation : `presentation/presentation.pdf` (26 diapositives principales : plan en 2, les 6 étapes en 6, ce que nous faisons en 7, pourquoi chaque outil en 8 ; puis 9 annexes A1-A9 : données, histoire, hasard, v2 contre v3, Node-RED, SHAP, API, mobile, problèmes techniques) ;
  - guide détaillé : `presentation/guide_presentation.pdf` (30 pages) ;
  - vidéo de démonstration : `presentation/demo_tetouan_power.mp4` (1 min 56, non commitée) ;
  - captures : `images_report/`, graphiques : `reports/*.png`.

## 9. Limites (à dire honnêtement)

- Zone 3 : à peine mieux que la copie de la veille ; gain non prouvé.
- Précision 2026 inconnue : pas de données publiques de Tétouan après 2017.
- Ville jamais vue : il faut réentraîner (Foum El Oued 3/7).
- Juillet moins bon qu'en version 2 ; pics exceptionnels sous-estimés (24 juillet : 48 962 prévus, 51 540 mesurés).
- Un seul jour à l'avance affiché (J+2 à J+6 validés, pas à l'écran).
- Calendrier à mettre à jour chaque année ; clé de l'API extractible de l'application mobile.
- Ne jamais dire « pour tout le Maroc » ni « le modèle a raison 95 % du temps ».

## 10. Pièges connus

- **Git Bash** : dans un heredoc, `\\` est réduit et `\r` devient un retour chariot. Écrire les scripts Python avec un éditeur, ou utiliser `chr(92)`.
- Toujours `PYTHONUTF8=1` sous Windows (Prefect, scripts).
- `reinitialiser_demo.bat` a besoin de MLflow ouvert ; il remet l'alias sur la version lue dans `models/model_info.json`.
- Si la démo dérive est interrompue (fenêtres fermées), `params.yaml` et les rapports restent modifiés : lancer `reinitialiser_demo.bat`.
- SHAP est lent sur la version 3 (arbres profonds) : `explain.n_global = 200`.
- Le moniteur Node-RED appelle `http://127.0.0.1:8082/health` : sans le port-forward Kubernetes sur 8082, il écrit une alerte toutes les 30 s dans `reports/alertes_api.log` (fichier non suivi par Git).
- Le bouton Node-RED « Réentraîner » crée une exécution Prefect : sans worker elle reste « Scheduled » (l'annuler dans Prefect) ; avec un worker, c'est un vrai réentraînement (puis `reinitialiser_demo.bat`).
- Prefect garde des exécutions du lundi en retard (aucun worker ce jour-là) : démarrer un worker `pool-tetouan` les lancerait toutes. Les annuler dans l'interface Prefect avant d'en démarrer un.
- `~/.node-red/flows.json` contient aussi les onglets d'un autre TP (désactivés) : ne pas y toucher. Copie avant correction : `flows.json.avant-v3`.
- Importer des mesures (page « Données ») remplace le mode démonstration : sauvegarder `donnees/mesures.db` avant, la remettre après (ou la supprimer : l'API la recrée avec 2017).
- Des conteneurs Airflow (port 8080) d'un autre TP démarrent avec Docker Desktop : ils ont été arrêtés le 8 décembre à la demande de l'utilisateur (pas supprimés).
- Kubernetes (kind) publie son API sur `127.0.0.1:56947`. Windows (WinNAT) réserve au démarrage des plages de ports au hasard : le 8 décembre, 56856–56955 contenait 56947 et `kubectl` était refusé. Corrigé définitivement (PowerShell administrateur) : `net stop winnat`, `netsh int ipv4 add excludedportrange protocol=tcp startport=56947 numberofports=1`, `net start winnat`, puis `docker restart tetouan-control-plane`.
- `flows/drift_retrain.py` appelle `dvc` : lancer dans un terminal où l'environnement est activé, sinon la tâche « donnees » échoue (`FileNotFoundError`).
- Ne jamais commiter `.env`, des secrets ou `settings.local.json`.
- Couvertures (diapositives, guide, rapport), depuis le 8 décembre 2026 : logos EMSI et Honoris (`images_report/logo_emsi.png`, `logo_honoris.jpg`), réalisé par Omar Zouhairi, Hiba Berni, Zineb Azoulay ; encadré par Pr. El Mehdi El Graoui.

## 11. Méthode de travail retenue

1. Toujours comparer à une méthode simple (copier la veille).
2. Fixer les règles avant de tester, et les écrire dans Git.
3. Dire les limites ; Tétouan décide, les autres villes informent.
4. Après chaque résultat confirmé : mettre à jour le rapport, cocher le README, refaire les captures.

## 12. Reste à faire

Fait le 8 décembre 2026 :
- vérification complète : 4 serveurs, MLflow production = version 4, 3 tests du modèle réussis, 22 tests de l'API, 10 tests du site ;
- bonus « date d'aujourd'hui » : `src/demo_2026.py` et `demo_2026.bat` (mesures de TEST = 2017 décalé en semaines entières), testé sur le site et le mobile, base restaurée ;
- Node-RED : message de dérive corrigé pour la version 3, les 3 chaînes retestées, annexe A5 et capture `images_report/nodered_v3.png` ;
- port Kubernetes unifié sur 8082 (rapport, guide, Node-RED).

Reste :
- annuler dans Prefect les exécutions Tétouan en retard (30 novembre, 7 décembre) et celle bloquée « Running » depuis le 6 décembre ;
- 9 décembre : répétition seulement (redémarrer le PC, démo complète chronométrée deux fois, clé USB avec les PDF et la vidéo) ;
- 10 décembre : présentation. Lancer la démo dérive au début (7 min), puis `reinitialiser_demo.bat` (et `demo_2026.bat restaurer` si le bonus a été fait).
