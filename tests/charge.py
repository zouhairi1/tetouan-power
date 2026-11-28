"""Envoie N requetes avec C clients simultanes et affiche la latence (TP 10).
Usage : python tests/charge.py http://localhost:8000/v1/predict 400 20
"""
import concurrent.futures as cf
import statistics
import sys
import time

import requests

URL = sys.argv[1]
N, C = int(sys.argv[2]), int(sys.argv[3])
H = {"X-API-Key": sys.argv[4]} if len(sys.argv) > 4 else {}
CORPS = {"horodatage": "2017-07-15T14:30:00", "temperature": 31.5, "humidity": 45.0,
         "wind_speed": 4.9, "general_diffuse_flows": 700.0, "diffuse_flows": 120.0}


def une():
    t = time.perf_counter()
    verif = "certs/client.pem" if URL.startswith("https") else True    # certificat local (HTTPS)
    requests.post(URL, json=CORPS, headers=H, timeout=30, verify=verif).raise_for_status()
    return (time.perf_counter() - t) * 1000


debut = time.perf_counter()
with cf.ThreadPoolExecutor(C) as ex:
    lat = sorted(ex.map(lambda _: une(), range(N)))
total = time.perf_counter() - debut
print(f"{N} requetes, {C} clients : {N / total:.0f} req/s, "
      f"mediane {statistics.median(lat):.1f} ms, p95 {lat[int(0.95 * N)]:.1f} ms")
