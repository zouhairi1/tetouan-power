"""Toute la communication avec l'API de prevision est ici, et nulle part ailleurs."""
from datetime import date

import requests
from django.conf import settings
from django.utils import timezone

ECARTS = ("ecart_temperature", "ecart_humidite", "ecart_vent")


class ServiceIndisponible(Exception):
    """Le message peut etre montre tel quel a l'utilisateur."""


class JourneeInconnue(Exception):
    pass


def jour_rejoue():
    """Les donnees datent d'aout 2017 : le 4 du mois, on rejoue le 4 aout 2017."""
    return date(2017, 8, timezone.localdate().day)


def prevoir_journee(jour, **ecarts):
    corps = {"jour": jour.isoformat(), **{c: ecarts.get(c) or 0 for c in ECARTS}}
    try:
        r = requests.post(f"{settings.API_URL}/v1/journee", json=corps, timeout=8,
                          headers={"X-API-Key": settings.API_KEY})
    except requests.RequestException as e:
        raise ServiceIndisponible("L'API de prévision ne répond pas.") from e
    if r.status_code == 404:
        raise JourneeInconnue
    if r.status_code == 429:
        raise ServiceIndisponible("Trop de demandes en une minute. Patientez un instant.")
    if not r.ok:
        raise ServiceIndisponible(f"L'API de prévision a refusé la demande (code {r.status_code}).")
    return r.json()


def resumer(points, champ):
    """Pic, creux et energie d'une courbe (un point toutes les 10 minutes)."""
    haut, bas = max(points, key=lambda p: p[champ]), min(points, key=lambda p: p[champ])
    return {"pic_kw": haut[champ], "pic_heure": haut["heure"], "creux_kw": bas[champ], "creux_heure": bas["heure"],
            "energie_mwh": sum(p[champ] for p in points) / 6 / 1000}
