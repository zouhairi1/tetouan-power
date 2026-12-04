"""Lit les mesures produites par la chaine MLOps (dossier reports/)."""
import json

from django.conf import settings

NOMS = {"heure": "Heure de la journée", "temperature": "Température", "humidity": "Humidité",
        "wind_speed": "Vent", "general_diffuse_flows": "Rayonnement général", "diffuse_flows": "Rayonnement diffus",
        "dayofweek": "Jour de la semaine", "is_weekend": "Week-end"}


def lire(nom):
    try:
        return json.loads((settings.RAPPORTS / nom).read_text(encoding="utf-8"))
    except (OSError, ValueError):                        # rapport pas encore produit : la page l'indique
        return None


def version():
    try:
        return json.loads((settings.PROJET / "models/model_info.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return None


def influences():
    shap = lire("shap.json")
    if not shap:
        return []
    parts = shap["global"]["part"]
    maxi = max(parts.values())
    return [{"nom": NOMS.get(k, k), "pourcent": v * 100, "largeur": round(v / maxi * 100, 1)}
            for k, v in sorted(parts.items(), key=lambda x: -x[1])]


def derive():
    r = lire("drift_prod.json")
    if not r:
        return []
    return [{"nom": NOMS.get(k, k), **v} for k, v in sorted(r["colonnes"].items(), key=lambda x: -x[1]["score"])]


def comparaison():
    fichiers = [("Moyenne par heure (référence)", "metrics_baseline.json"), ("Forêt aléatoire", "metrics_foret.json"),
                ("FLAML (LightGBM)", "metrics_flaml.json")]
    lignes = [{"nom": n, **m} for n, f in fichiers if (m := lire(f))]
    if lignes:
        min(lignes, key=lambda x: x["test_mae"])["meilleur"] = True
    return lignes
