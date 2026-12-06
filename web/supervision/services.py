"""Lit les mesures produites par la chaine MLOps (dossier reports/)."""
import json

from django.conf import settings

NOMS = {"jours_precedents": "Jours précédents", "calendrier_marocain": "Calendrier marocain", "jour": "Jour de la semaine", "heure": "Heure de la journée",
        "zone": "Zone", "tendance": "Tendance de la veille",
        "niveau": "Consommation habituelle", "r_2j": "Évolution sur 2 jours", "r_7j": "Évolution sur 7 jours",
        "r_moy7": "Écart à la moyenne de la semaine", "d_niveau": "Évolution de la consommation habituelle"}
ZONES = {"zone1": "Zone 1", "zone2": "Zone 2", "zone3": "Zone 3"}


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
    fichiers = [("Copier la veille (référence)", "metrics_baseline.json"), ("Arbres extrêmement aléatoires", "metrics_extra_arbres.json"),
                ("FLAML", "metrics_flaml.json")]
    lignes = [{"nom": n, **m} for n, f in fichiers if (m := lire(f))]
    if lignes:
        min(lignes, key=lambda x: x["test_mae"])["meilleur"] = True
    return lignes


def par_zone(comparaison):
    """Erreur du modele retenu et de la copie de la veille, zone par zone, en aout."""
    if not comparaison:
        return []
    retenu = next(m for m in comparaison if m.get("meilleur"))
    return [{"nom": nom, "modele": retenu[f"prod_mape_{z}"], "veille": comparaison[0][f"prod_mape_{z}"]} for z, nom in ZONES.items()]
