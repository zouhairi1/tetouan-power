# Tétouan Power — Prévision de la consommation électrique

Chaîne MLOps complète pour prévoir la consommation électrique de Tétouan (3 zones et total de la ville,
toutes les 10 minutes), détecter la dérive des données en production et déclencher un
réentraînement.

Données : [Power Consumption of Tetouan City](https://archive.ics.uci.edu/dataset/849/power+consumption+of+tetouan+city)
(UCI, Salam et El Hibaoui, Université Abdelmalek Essaadi, 2018) — 52 416 mesures de 2017,
température, humidité, vent, rayonnement diffus, consommation des 3 zones. Aucune valeur manquante.

## Stack technique : 8 familles et TP de référence

Chaque outil est relié au TP du module où il a été pratiqué.
`nouveau` = outil de la carte du cours pas encore pratiqué en TP ; `↗TP n` = il prolonge ce TP.

| Famille | Outil | TP de référence | Rôle dans le projet |
|---|---|---|---|
| 1 · Code | [Git](https://git-scm.com/) | TP1, TP3, TP4, TP7, TP8, TP9 | versionner le code, les paramètres et les fichiers `.dvc` |
| 1 · Code | [GitHub Actions](https://docs.github.com/actions) | cours · TP7 | lancer les tests à chaque push (CI) |
| 2 · Données | [DVC](https://dvc.org/) | TP1, TP4, TP7 | versionner les données et rejouer le pipeline (`dvc repro`) |
| 3 · Expériences | [MLflow](https://mlflow.org/) | TP1, TP2, TP3, TP6, TP8 | suivre les essais, registre de modèles, alias `production` |
| 3 · Expériences | [Optuna](https://optuna.org/) | nouveau · ↗TP5 | régler les hyperparamètres |
| 3 · Expériences | [FLAML](https://microsoft.github.io/FLAML/) | TP5, TP6 | AutoML : trouver le meilleur modèle avec un budget d'essais |
| 4 · Pipelines | [Prefect](https://www.prefect.io/) | TP7, TP8 | réentraînement planifié, règle de qualité, réaction à la dérive |
| 4 · Pipelines | [Node-RED](https://nodered.org/) | TP7 | commandes low-code : bouton « Réentraîner » (API Prefect), état de la dérive, surveillance de l'API |
| 5 · Packaging | [Docker](https://www.docker.com/) | TP9, TP10 | image reproductible du service, sans secret, utilisateur non root |
| 6 · Service | [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) | TP9, TP10 | API REST de prévision (`/health`, `/v2/modele`, `/v2/journee`, `/v2/mesures`), schémas Pydantic, plusieurs processus |
| 6 · Service | [pytest](https://docs.pytest.org/) | TP10 | tests automatiques de l'API (`TestClient`) |
| 6 · Service | Sécurité de l'API : HTTPS ([trustme](https://trustme.readthedocs.io/)), clé d'API, [python-dotenv](https://pypi.org/project/python-dotenv/) | TP10 | les 8 bonnes pratiques : HTTPS, clé d'API, secrets hors du code, validation, limite de débit, erreurs discrètes, conteneur non root, journal sans données personnelles |
| 6 · Service | [Django](https://www.djangoproject.com/) | TP11 | site web de pilotage : appelle l'API, garde l'historique, administration |
| 6 · Service | [React Native](https://reactnative.dev/) ([Expo](https://expo.dev/)) | TP11 | application mobile pour le technicien de terrain |
| 7 · Suivi prod | [Evidently](https://www.evidentlyai.com/) | nouveau | détecter la dérive des données (hiver/printemps → été) |
| 7 · Suivi prod | [Prometheus](https://prometheus.io/) | nouveau | collecter les métriques du service (latence, erreurs) |
| 7 · Suivi prod | [Grafana](https://grafana.com/) | nouveau | tableau de bord : prévision, erreur, dérive |
| 8 · Infra | [Kubernetes (kind)](https://kubernetes.io/) | TP9 | déployer le service (Deployment, Service, répliques) |

Les TP du module :
TP1 boîte à outils MLOps · TP2 pipeline simple et validation des données · TP3 registre MLflow ·
TP4 versioning DVC · TP5 AutoML et low-code · TP6 déploiement d'un modèle AutoML ·
TP7 automatisation (Prefect, Node-RED) · TP8 explicabilité (SHAP, LIME, Fairlearn) ·
TP9 conteneurs sur Kubernetes (Docker, FastAPI, kind) ·
TP10 construire, déployer et sécuriser l'API REST (FastAPI, tests, charge, 8 pratiques de sécurité) ·
TP11 applications web et mobile (Flask, Django, Flutter ou React Native).

## Scénario de démonstration

- **Entraînement** : janvier à juin.
- **Test** : juillet.
- **Production simulée** : août → la consommation ne ressemble plus au passé, Evidently détecte la dérive,
  Prefect relance l'entraînement.
- **Contrôle final** : septembre à décembre, jamais utilisés par le projet.

## Checklist d'avancement

Cochez `[x]` quand l'étape est terminée et vérifiée.

### 0. Mise en place
- [x] Dossier projet et données copiées dans `data/raw/`
- [x] Environnement `.venv` dédié + `requirements.txt` (pandas < 3.1 : compatibilité Evidently)
- [x] `git init` + `.gitignore`
- [x] `dvc init` + `dvc add data/raw/tetouan_power.csv`
- [x] (optionnel) remote DVC local `C:\dvcstore` + `dvc push`

### 1. Code — Git (TP 1, 3, 4)
- [ ] Commits réguliers, une étape = un commit
- [ ] (bonus) GitHub Actions : tests à chaque push

### 2. Données — DVC + validation (TP 2, 4)
- [x] `src/prepare.py` : nettoyage, variables temporelles, découpage chronologique
- [x] `src/validate.py` : contrôles qualité (colonnes, valeurs manquantes, bornes)
- [x] `dvc.yaml` + `params.yaml` : pipeline rejouable avec `dvc repro` (étapes `prepare` → `validate`)

### 3. Expériences — MLflow + FLAML (TP 1, 3, 5, 6)
- [x] Modèle de référence (copier la veille) dans MLflow
- [x] Arbres extrêmement aléatoires + FLAML comparés dans MLflow (MAE, RMSE, R²) — `src/train.py`
- [ ] (bonus) réglage des hyperparamètres avec Optuna, essais suivis dans MLflow
- [x] 15 méthodes comparées, contrôle sur 4 mois jamais vus — `src/comparer.py`
- [x] 3 tests du modèle, règles fixées avant (mois jamais vus, pic du jour, 3 autres villes du Maroc) — `src/verifier_modele.py` : 3 réussis
- [x] Version 3 : 6 améliorations essayées, règles fixées avant — `src/essai_ameliorations.py` ; calendrier marocain + Laâyoune et Boujdour gardés (3,88 → 3,71 %), modèle de secours si hier manque, météo inutile
- [x] Modèle version 4 dans MLflow, image `tetouan-power:3.0` sur Kubernetes, 22 tests API + 10 tests site
- [x] Meilleur modèle enregistré dans le registre, alias `production` — `src/register.py`

### 4. Pipelines — Prefect (TP 7)
- [x] `flows/retrain.py` : valider → entraîner → règle de qualité → promouvoir
      (règle : battre la baseline et erreur de test ≤ 5 %, dans `params.yaml`)
- [x] Déploiement planifié (cron hebdomadaire) + worker — pool `pool-tetouan`, déploiement `tetouan-hebdomadaire`
- [x] Node-RED (TP 7) : `nodered/flows_tetouan.json` — bouton « Réentraîner » (API Prefect),
      état de la dérive (Evidently), surveillance de l'API (alerte dans `reports/alertes_api.log`)
- [x] Réentraînement déclenché par la dérive — `flows/drift_retrain.py` (fenêtre élargie,
      règle champion / challenger)

### 5. Packaging — Docker (TP 9, 10)
- [x] `Dockerfile` + `.dockerignore` (exclut `.env`, `certs`, `tests`) + `requirements-api.txt`
      (seulement les bibliothèques du service, versions figées)
- [x] Image `tetouan-power:2.0` construite et testée
- [x] Aucun secret dans l'image (`docker history` vide de clé) — pratique 3
- [x] Utilisateur non root (`USER app`) — pratique 7

### 6. Service — API REST FastAPI (TP 9, 10)
- [x] `src/export_model.py` : modèle `production` du registre → `models/model.pkl` (l'API ne
      dépend pas du serveur MLflow)
- [x] `api/main.py` en six étapes : modèle chargé une seule fois, schéma d'entrée (types, bornes,
      `extra="forbid"`), schéma de sortie, routes `/health`, `/v2/modele`, `/v2/journee`, `/v2/mesures`, journal
- [x] `api/mesures.py` : mesures du client gardées en base ; `api/prevision.py` : prévision corrigée en cours de journée
- [x] Codes HTTP vérifiés : 200, 422 (donnée refusée), 404, 405
- [x] `tests/test_api.py` : `python -m pytest -q` → 20 passed
- [x] Mesure de charge (`tests/charge.py`) : 1 processus vs `--workers 2` (req/s, médiane, p95)

### 6 bis. Sécurité de l'API — les 8 pratiques (TP 10)
- [x] 1 · HTTPS (certificat local `trustme`, `--ssl-certfile`)
- [x] 2 · Clé d'API forte (`X-API-Key`, `secrets.compare_digest`)
- [x] 3 · Secrets hors du code : clé dans `.env`, jamais commitée
- [x] 4 · Validation stricte des entrées (422 sur données piégées)
- [x] 5 · Limite de débit par clé (429 au-delà de N requêtes/minute)
- [x] 6 · Erreurs discrètes (pas de trace renvoyée au client)
- [x] 7 · Conteneur sans privilèges
- [x] 8 · Journal sans données sensibles (id, version, prévision, durée)

### 7. Suivi prod — Evidently + SHAP (TP 8)
- [x] `monitoring/drift.py` : rapport Evidently référence vs juin et vs été (HTML + image PNG)
- [x] `src/explain.py` : explication SHAP des prévisions (pic de juillet, importance globale, effet de la semaine passée)
- [x] Alerte de dérive → réentraînement (`flows/drift_retrain.py`)
- [ ] (bonus) métriques du service exposées à Prometheus
- [ ] (bonus) tableau de bord Grafana : prévision, erreur, dérive

### 8. Infra — Kubernetes (TP 9)
- [x] `k8s/deployment.yaml` + `k8s/service.yaml` (2 répliques, clé dans un Secret, sondes `/health`,
      utilisateur non root imposé)
- [x] Déploiement sur un cluster kind, 2 répliques, mesures sur un volume partagé
- [x] Tests dans le cluster : prévision via le Service, répartition entre les pods, auto-réparation

### 9. Applications web et mobile (TP 11)

**Idée** : une salle de contrôle de l'électricité de Tétouan. L'opérateur l'ouvre pour répondre à une
question : *quand aura lieu le pic de la journée, et à quel niveau ?*

```
Site web Django ─────────┐
                         ├──► API FastAPI ──► modèle
Application mobile ──────┘
```

Sans données récentes, la page « Aujourd'hui » rejoue une journée d'août 2017, et l'indique. Pour utiliser de vraies
données, importer au moins 7 jours de mesures dans la page « Données ».

**API**
- [x] Route de prévision d'une journée complète + CORS
- [x] Tests de la nouvelle route

**Site web (Django)**
- [x] Connexion avec les comptes Django
- [x] Aujourd'hui : courbe de 24 h, prévision corrigée en direct, marge d'erreur, pic de la ville et de chaque zone
- [x] Simulateur : et si la consommation de la veille avait été plus forte ? et un jour férié ?
- [x] Historique : prévisions enregistrées, filtres, export CSV
- [x] Modèle : version, erreur moyenne, dérive des données, variables influentes (SHAP)
- [x] Données : importer les mesures d'un client (CSV)
- [x] Administration Django standard (apparence d'origine)

**Application mobile (React Native, Expo)**
- [x] Aujourd'hui : prochain pic et courbe de la journée, pour la ville ou une zone
- [x] Simuler : effet d'une veille plus forte ou d'un jour férié
- [x] Hors connexion : dernière prévision enregistrée

**Design et architecture**
- [x] Identité commune au web et au mobile : blanc de chaux, vert zellige, safran réservé au pic
- [x] Écrans de chargement, d'absence de données et d'erreur
- [x] Fonctionne sans internet
- [x] Architecture des frameworks respectée : applications, modèles, formulaires, vues, gabarits et
      fichiers statiques (Django) ; écrans, composants et service d'API séparés (Expo)

**Démarrer** : double-cliquer sur `demarrer.bat` (API, site et application mobile dans trois fenêtres).

| Quoi | Adresse |
|---|---|
| Site web | http://localhost:8090 |
| Application mobile dans le navigateur | http://localhost:8083 |
| Application mobile sur téléphone (même wifi) | QR code de la fenêtre « mobile », avec Expo Go |

**Démonstration de la dérive** (environ 2 minutes) : démarrer MLflow (`mlflow server --host 127.0.0.1 --port 5000 --workers 1`)
et Prefect (`prefect server start`), puis `python flows/drift_retrain.py`. Ensuite, `reinitialiser_demo.bat` remet tout à zéro.

Première installation seulement : `pip install -r requirements.txt`, puis dans `web/`
`python manage.py migrate` et `python manage.py createsuperuser`, et dans `mobile/` `npm install`.
La clé de l'API va dans `mobile/.env.local` (`EXPO_PUBLIC_API_KEY=...`), jamais commité. Une clé placée
dans une application mobile peut être extraite : pour une vraie mise en service, il faudrait une connexion par utilisateur.

### 10. Rendu
- [x] Rapport `reports/rapport.md` (résultats, captures)
- [ ] Démonstration de 5 minutes répétée

## Arborescence

```
tetouan-power/
├── data/raw/            données brutes (suivies par DVC)
├── data/prepared/       données préparées (sorties du pipeline)
├── src/                 préparation, validation, entraînement, explication
├── flows/               workflows Prefect
├── api/                 service FastAPI
├── web/                 site Django
├── mobile/              application React Native
├── monitoring/          rapports Evidently
├── models/              modèle exporté pour le service
├── k8s/                 manifestes Kubernetes
├── tests/               tests de l'API et mesure de charge
├── .env                 clé d'API (jamais commitée, exclue de l'image)
├── certs/               certificat HTTPS local (jamais commité)
└── reports/             métriques, graphiques, rapport
```
