"""Toute la communication avec l'API de prevision est ici, et nulle part ailleurs."""
import requests
from django.conf import settings
from django.utils import timezone


class ServiceIndisponible(Exception):
    """Le message peut etre montre tel quel a l'utilisateur."""


class JourneeInconnue(Exception):
    pass


def appeler(route, corps, delai=8):
    try:
        r = requests.post(f"{settings.API_URL}{route}", json=corps, timeout=delai,
                          headers={"X-API-Key": settings.API_KEY})
    except requests.RequestException as e:
        raise ServiceIndisponible("L'API de prévision ne répond pas.") from e
    if r.status_code == 404:
        raise JourneeInconnue
    if r.status_code == 409:
        raise ServiceIndisponible("Il faut 7 jours de mesures sans interruption pour prévoir une journée.")
    if r.status_code == 429:
        raise ServiceIndisponible("Trop de demandes en une minute. Patientez un instant.")
    if not r.ok:
        raise ServiceIndisponible(f"L'API de prévision a refusé la demande (code {r.status_code}).")
    return r.json()


def prevoir_journee(zone="ville", jour=None, en_cours=False, ecart_hier=0, jour_ferie=False):
    """en_cours : corrige la suite de la journee avec les mesures recues jusqu'a maintenant."""
    corps = {"zone": zone, "ecart_hier": ecart_hier or 0, "jour_ferie": bool(jour_ferie)}
    if jour:
        corps["jour"] = jour.isoformat()
    if en_cours:
        corps["maintenant"] = timezone.localtime().strftime("%H:%M")
    return appeler("/v2/journee", corps)


def envoyer_mesures(lignes):
    """Envoie les mesures par paquets de 5 000. Renvoie la derniere reponse de l'API."""
    for i in range(0, len(lignes), 5000):
        reponse = appeler("/v2/mesures", {"mesures": lignes[i:i + 5000]}, delai=30)
    return reponse


def resumer(points, champ):
    """Pic, creux et energie d'une courbe (un point toutes les 10 minutes). None si la journee n'est pas finie."""
    if any(p[champ] is None for p in points):
        return None
    haut, bas = max(points, key=lambda p: p[champ]), min(points, key=lambda p: p[champ])
    return {"pic_kw": haut[champ], "pic_heure": haut["heure"], "creux_kw": bas[champ], "creux_heure": bas["heure"],
            "energie_mwh": sum(p[champ] for p in points) / 6 / 1000}
