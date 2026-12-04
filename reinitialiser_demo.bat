@echo off
rem Remet la demonstration a zero apres flows\drift_retrain.py. Le serveur MLflow (port 5000) doit etre demarre.
cd /d "%~dp0"
set PYTHONUTF8=1
set PATH=%CD%\.venv\Scripts;%PATH%
git checkout -- params.yaml dvc.lock models monitoring reports/*.json reports/*.png
dvc checkout
python -c "import sys; sys.path.insert(0, 'src'); from commun import *; connecter_mlflow(); mlflow.MlflowClient().set_registered_model_alias(NOM_MODELE, 'production', '1')"
python src/export_model.py
