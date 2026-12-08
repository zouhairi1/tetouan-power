# Tétouan Power — vérifier tout le projet soi-même, étape par étape

À faire avant la présentation (mercredi 9 décembre, puis le jeudi matin en version courte : étapes 1, 2, 3, 6, 15).
Cocher chaque case. Si un résultat ne correspond pas, voir la colonne « Si ça ne marche pas » ou la fin du fichier.

Règles : ne jamais afficher ni envoyer le fichier `.env` ; ne pas toucher aux conteneurs Airflow (port 8080) ;
après chaque démonstration qui change le modèle ou les données, remettre à zéro (étapes 9 et 12).

Dans **chaque** terminal :
```
cd C:\Users\DELL\Downloads\tp_mlops\tetouan-power
.venv\Scripts\activate
set PYTHONUTF8=1
```

---

## Étape 1 — L'état du projet (1 min)

```
git branch --show-current
git status --short
```
- [ ] La branche est `nouveau-modele`.
- [ ] `git status` n'affiche rien (ou seulement `presentation/demo_tetouan_power.mp4`, la vidéo non suivie).

## Étape 2 — Démarrer les serveurs (3 min)

| Terminal | Commande | Adresse | Attendu |
|---|---|---|---|
| 1 | `mlflow server --host 127.0.0.1 --port 5000 --workers 1` | http://127.0.0.1:5000 | page MLflow |
| 2 | `prefect server start` | http://127.0.0.1:4200 | tableau de bord Prefect |
| — | double-cliquer sur `demarrer.bat` | http://localhost:8090 | page de connexion du site |
|   | (ouvre l'API, le site et le mobile) | http://localhost:8083 | application mobile |
|   |  | http://localhost:8010/docs | documentation de l'API |

- [ ] Les 5 adresses s'ouvrent.
- [ ] http://localhost:8010/health affiche `{"statut":"ok","modele_charge":true}`.

## Étape 3 — Le bon modèle est en production (1 min)

MLflow → **Models** → `tetouan-power`.
- [ ] L'alias **production** est sur la **version 4**.
- [ ] `models/model_info.json` contient `"version": 4` (ou `"4"`).

Si ce n'est pas la version 4 : lancer `reinitialiser_demo.bat` (MLflow ouvert).

## Étape 4 — Les preuves du modèle (2 min)

```
python src/verifier_modele.py
```
- [ ] Test 1 : RÉUSSI — 2,7 / 3,3 / 5,2 % contre 3,8 / 6,0 / 5,5 % (copier la veille).
- [ ] Test 2 : RÉUSSI — 3 zones sur 3.
- [ ] Test 3 : RÉUSSI — 11 zones sur 15.

Ensuite : `git checkout -- reports/verification.json` (le script réécrit ce fichier ; seule la 16e décimale change).

## Étape 5 — Les tests automatiques (1 min)

```
python -m pytest -q
cd web
python manage.py test
cd ..
```
- [ ] API : **22 passed**.
- [ ] Site : **Ran 10 tests … OK**.

## Étape 6 — Le site web, page par page (5 min)

Se connecter sur http://localhost:8090 avec le compte `admin`.

| Page | Action | Attendu | OK |
|---|---|---|---|
| Aujourd'hui | lire le titre | « Pic prévu à … », sous-titre « Démonstration : nous rejouons le … août 2017 » | [ ] |
| Aujourd'hui | regarder la courbe | courbe noire (mesure) dans la zone claire (marge) presque partout | [ ] |
| Aujourd'hui | cliquer « Journée complète » | toute la journée affichée | [ ] |
| Simulateur | choisir le 24 août 2017, cocher « jour férié » | le pic baisse de **4 114 kW** | [ ] |
| Simulateur | décocher, mettre le curseur à +15 % | le pic monte d'environ 5 % | [ ] |
| Historique | ouvrir | les prévisions enregistrées ; « Exporter en CSV » télécharge un fichier | [ ] |
| Modèle | ouvrir | juillet 3,7 % contre 4,6 % ; août zone 3 : 5,6 % contre 4,0 % (copie meilleure, affiché honnêtement) | [ ] |
| Modèle | descendre | dérive (Evidently) et influences (jours précédents 53 %) | [ ] |
| Données | ouvrir | formulaire d'import CSV et format attendu | [ ] |
| Administration | http://localhost:8090/admin | administration Django standard | [ ] |

## Étape 7 — L'application mobile (2 min)

http://localhost:8083 (F12 puis Ctrl+Maj+M pour la taille d'un téléphone).
- [ ] Onglet « Aujourd'hui » : même pic que sur le site.
- [ ] Onglet « Simuler » : trois fois « + » (+15 %), « Calculer la prévision » → un nouveau pic et l'écart avec une journée normale.

## Étape 8 — MLflow et Prefect (2 min)

- [ ] MLflow → **Experiments** : les runs `baseline-copier-hier`, `extra_arbres`, `flaml`, `secours_j2`.
- [ ] Prefect → **Runs** : **annuler** les anciennes exécutions Tétouan en retard ou bloquées
      (**evasive-ferret**, **vehement-avocet**, **primitive-goat** : ouvrir chacune → Cancel).
      Ne pas toucher aux exécutions `reentrainement-fraude` (autre TP).

Pourquoi : un worker `pool-tetouan` lancerait toutes les exécutions en retard, donc plusieurs réentraînements.

## Étape 9 — La boucle dérive → réentraînement (8 min)

```
python flows/drift_retrain.py
```
Ne **pas** fermer MLflow ni Prefect pendant ce temps (environ 7 minutes).
- [ ] Prefect → Runs : le flux `reentrainement-sur-derive` passe au vert (Completed).
- [ ] Son journal indique « challenger accepté » ou « refusé ».

Remise à zéro (obligatoire) :
```
reinitialiser_demo.bat
git status --short
```
- [ ] MLflow : production de nouveau sur la **version 4**.
- [ ] `git status` est de nouveau vide (sauf la vidéo).

## Étape 10 — Docker et Kubernetes (5 min, facultatif)

Démarrer **Docker Desktop**, attendre une minute.
```
kubectl config use-context kind-tetouan
kubectl get pods
kubectl port-forward service/tetouan-api 8082:80
```
- [ ] 2 pods `Running`.

Si `kubectl` répond « connection refused » sur `127.0.0.1:56947` : Windows a réservé ce port au démarrage.
Vérifier avec `docker port tetouan-control-plane` (rien affiché = problème). Correction définitive, une seule fois,
dans PowerShell **administrateur** (fait le 8 décembre 2026 ; à refaire seulement si la règle a disparu) :
```
net stop winnat
netsh int ipv4 add excludedportrange protocol=tcp startport=56947 numberofports=1
net start winnat
```
puis `docker restart tetouan-control-plane`.
- [ ] Dans un autre terminal : `curl.exe http://localhost:8082/health` → `"statut":"ok"`.

Laisser le port-forward ouvert pour l'étape 11.

## Étape 11 — Node-RED (3 min)

Terminal : `node-red`, puis http://localhost:1880, onglet **Tetouan Power**, panneau de débogage à droite.

| Bouton (petit carré à gauche) | Attendu | OK |
|---|---|---|
| Etat de la derive | « Derive (prod) : 5 variables sur 5, REENTRAINEMENT CONSEILLE ; consommation habituelle (niveau) : score 0.99 pour un seuil de 0.1 » | [ ] |
| (rien à faire) surveillance | « ok » sous « API disponible » si l'étape 10 tourne ; sinon une alerte toutes les 30 s (normal) | [ ] |
| Reentrainer le modele | « Reentrainement … cree, etat : Scheduled » | [ ] |

Après le bouton « Reentrainer » : dans Prefect, **annuler** l'exécution créée (sans worker, le modèle ne change pas).

## Étape 12 — Bonus : la date d'aujourd'hui (3 min)

```
demo_2026.bat
```
- [ ] Le terminal affiche « base de l'API sauvegardee » et « fichier de TEST ecrit … (environ 1 200 lignes) ».
- [ ] Site → Données → importer `donnees\mesures_TEST_2026_decalees_de_2017.csv` → « … mesures importées ».
- [ ] Aujourd'hui : **la date du jour**, « Maintenant, hh:mm », le pic prévu ce soir.
- [ ] Mobile : la même chose.

Remise à zéro (obligatoire) :
```
demo_2026.bat restaurer
```
- [ ] Aujourd'hui rejoue de nouveau **août 2017**.

Phrase à dire : « Ce sont les mesures de Tétouan de 2017 décalées d'un nombre entier de semaines : l'application
accepte n'importe quelle date ; la précision en 2026 reste à vérifier avec les données du distributeur. »

## Étape 13 — Les documents (3 min)

- [ ] `presentation/presentation.pdf` : 26 pages (2 : plan ; 6 à 8 : les 6 étapes et le pourquoi de chaque outil ; 20 : site + mobile ; 22 : problèmes du modèle et techniques) ; les détails (Node-RED, SHAP, API, mobile…) sont dans le guide, D1 à D9.
- [ ] `presentation/guide_presentation.pdf` : 33 pages ; une entrée par diapositive (1 à 25) + réponses détaillées D1 à D9 ; section 17 = démonstration.
- [ ] `reports/latex/rapport_tetouan_power.pdf` : 44 pages ; couverture avec les logos EMSI et Honoris, les noms (Omar Zouhairi, Hiba Berni, Zineb Azoulay) et l'encadrant (Pr. El Mehdi El Graoui), comme les deux autres PDF.
- [ ] `presentation/demo_tetouan_power.mp4` : la vidéo se lit (1 min 56).
- [ ] Copier ces 4 fichiers sur une clé USB (plan B).

## Étape 14 — Répétition chronométrée (30 min)

- [ ] Diapositives : environ 18 minutes.
- [ ] Démonstration (guide, section 17) : environ 5 minutes.
- [ ] Le message en 30 secondes et les chiffres à connaître (guide, sections 1 et dernière) : dits sans lire.

## Étape 15 — Tout fermer et vérifier (1 min)

- Fermer les fenêtres de `demarrer.bat`, MLflow, Prefect, Node-RED et le port-forward (Ctrl+C).
- [ ] `git status --short` : vide (sauf la vidéo).
- [ ] MLflow production = version 4 (à revérifier au prochain démarrage).
- [ ] Aujourd'hui rejoue août 2017 (base restaurée).

---

## Si ça ne marche pas

| Problème | Solution |
|---|---|
| Le site affiche « service indisponible » | l'API (8010) n'est pas lancée : fermer les fenêtres, relancer `demarrer.bat` |
| MLflow très lent | attendre 20 secondes : il charge beaucoup de runs |
| La production n'est pas la version 4 | `reinitialiser_demo.bat` avec MLflow ouvert |
| `params.yaml` ou des rapports modifiés après la démo dérive | `reinitialiser_demo.bat` |
| Le site montre une date de 2026 au lieu d'août 2017 | `demo_2026.bat restaurer` |
| Port déjà utilisé (8010, 8090, 8083…) | une ancienne fenêtre tourne encore : la fermer, ou redémarrer le PC |
| `dvc` introuvable | utiliser `.venv\Scripts\dvc.exe` |
| Node-RED : alerte toutes les 30 s | normal sans Kubernetes : faire l'étape 10, ou l'expliquer |
| `kubectl` : connection refused sur 127.0.0.1:56947 | port réservé par Windows : voir l'étape 10 (WinNAT) |
| `drift_retrain.py` échoue à la tâche « donnees » (`FileNotFoundError`) | l'environnement n'est pas activé : `.venv\Scripts\activate` puis relancer ; avant, `git checkout -- params.yaml monitoring/drift_prod.html` |
| PC lent, Airflow (autre TP) démarré avec Docker | arrêter les conteneurs `airflow-docker-*` dans Docker Desktop |
| Erreur d'accents ou d'emoji dans un terminal | `set PYTHONUTF8=1` |
