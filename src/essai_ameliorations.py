"""Essai de six ameliorations du modele, chacune comparee au modele actuel. Regles fixees AVANT de lancer.

Chaque candidat est un extra-arbres avec les memes reglages que le modele actuel (params.yaml), appris
sur les memes donnees (Tetouan, janvier a juin 2017), sauf ce que l'amelioration change.

  actuel  le modele actuel, reappris avec ce code (reference)
  A       calendrier : jour ferie, veille feriee, Ramadan, veille de Ramadan (src/calendrier.py)
  B       plus de donnees : + Laayoune et Boujdour jusqu'a aout 2023 (Foum El Oued reste jamais vue)
  C       plusieurs jours a l'avance : un modele par horizon, de J+2 a J+7
  D       un jour manquant : la veille manque, on utilise le modele J+2 ou on recopie l'avant-veille
  E       un modele pour la zone 3 seule
  F       meteo : F1 meteo mesuree du jour (limite haute, impossible en service) ;
          F2 previsions meteo reelles de la veille (si les archives existent)

Regle pour garder A, B ou F2 (fixee avant) :
  1. l'erreur moyenne des 3 zones de Tetouan, septembre a decembre 2017, baisse ;
  2. aucune zone de Tetouan n'est prouvee pire (intervalle a 95 % du gain jour par jour sous 0) ;
  3. dans les 15 zones des autres villes, de septembre 2023 a mai 2024, l'erreur ne monte pas
     dans au moins 8 zones.
  E est garde si l'erreur de la zone 3 baisse et si elle n'est pas prouvee pire.
  C : un horizon est garde s'il fait mieux que la meilleure methode simple (copier le dernier jour
      connu, ou le meme jour de la semaine passee) dans au moins 2 zones sur 3.
  D : la meilleure des deux solutions est gardee si elle fait mieux que copier le dernier jour connu
      dans au moins 2 zones sur 3.
  F1 n'est jamais garde (meteo du jour inconnue a l'avance) : il dit seulement combien la meteo peut apporter.
Si plusieurs ameliorations sont gardees, leur combinaison est testee avec les memes regles.

Les 5 criteres d'un bon modele (Tetouan, septembre a decembre 2017), affiches pour chaque candidat :
  mieux que copier la veille (prouve) dans 2 zones sur 3 ; heure du pic a 1 h pres >= 80 % des jours ;
  erreur sur le pic < 5 % ; erreur moyenne < 5 % ; marge a 90 % qui contient vraiment ~90 % des mesures.

Lancer depuis le dossier tetouan-power : python src/essai_ameliorations.py
Sortie : reports/essai_ameliorations.json
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import ExtraTreesRegressor

from calendrier import variables_calendrier
from prepare import RAW, charger, nettoyer
from variables import CALENDRIER, PAR_JOUR, ajouter_temps
from verifier_modele import VILLES, confiance, lire_ville

PARAMS = yaml.safe_load(open("params.yaml", encoding="utf-8"))
T, FEN = PARAMS["train"], PARAMS["prepare"]
DEBUT_CONTROLE = "2017-09-01"
FIN_VILLES = "2023-09-01"                                # B apprend avant, tout le monde est teste apres
PASSE = ["r_2j", "r_7j", "r_moy7", "d_niveau", "d_minuit"]
BASE = ["zone"] + CALENDRIER + PASSE
CAL = ["ferie", "veille_ferie", "ramadan", "veille_ramadan"]
METEO = ["temp", "d_temp"]
METEO_PREVUE = Path("data/autres_villes/meteo_prevue.csv")


# --- variables, pour un horizon h (h = 1 : le modele actuel) ---------------------------------
def lignes(dt, y, numero, h=1, trou=False, temperature=None):
    """Une ligne par instant pour une zone. h : la derniere journee connue est J-h.
    trou : la veille manque et elle est remplacee par l'avant-veille (solution D2)."""
    d = ajouter_temps(pd.DataFrame({"datetime": pd.to_datetime(np.asarray(dt))}))
    y = pd.Series(np.asarray(y, dtype=float))
    jour = d["datetime"].dt.normalize()
    dec = {k: y.shift(k * PAR_JOUR) for k in range(1, h + 8)}
    moy, der = y.groupby(jour).mean(), y.groupby(jour).last()
    if trou:                                             # J-1 inconnu : on recopie J-2
        dec[1] = dec[2]
    m = {k: moy.shift(k) for k in range(1, h + 8)}
    r = {k: der.shift(k) for k in range(1, h + 8)}
    if trou:
        m[1], r[1] = m[2], r[2]
    d["zone"], d["conso"], d["hier"], d["semaine"] = numero, y, dec[h], dec[7]
    d["niveau"] = jour.map(sum(m[k] for k in range(h, h + 7)) / 7)
    ecarts = {"r_2j": dec[h + 1] - dec[h], "r_7j": dec[7] - dec[h],
              "r_moy7": sum(dec[k] for k in range(h, h + 7)) / 7 - dec[h],
              "d_niveau": jour.map(m[h] - m[h + 1]), "d_minuit": jour.map(r[h] - r[h + 1])}
    for nom, v in ecarts.items():
        d[nom] = v / d["niveau"]
    d = pd.concat([d, variables_calendrier(d["datetime"])], axis=1)
    if temperature is not None:
        t = pd.Series(np.asarray(temperature, dtype=float))
        d["temp"], d["d_temp"] = t, t - t.shift(h * PAR_JOUR)
    d["ecart"] = (d["conso"] - d["hier"]) / d["niveau"]
    d["jour"] = jour
    return d


def tetouan(h=1, trou=False):
    brut = nettoyer(charger(RAW))
    return pd.concat([lignes(brut["datetime"], brut[f"zone{n}"], n, h, trou, brut["temperature"])
                      for n in (1, 2, 3)], ignore_index=True)


def villes(noms=VILLES):
    parties = []
    for ville, fichier in noms.items():
        d = lire_ville(f"data/autres_villes/{fichier}.csv")
        for c in d.columns:
            x = lignes(d.index, d[c], 1)
            x["serie"] = f"{ville} {c.replace('zone', 'zone ')}"
            parties.append(x)
    return pd.concat(parties, ignore_index=True)


def entrainer(df, variables):
    df = df.dropna(subset=variables + ["ecart"])
    m = ExtraTreesRegressor(n_estimators=T["et_n_estimators"], min_samples_leaf=T["et_min_samples_leaf"],
                            max_features=T["et_max_features"], n_jobs=-1, random_state=T["seed"])
    return m.fit(df[variables], df["ecart"])


def prevoir(modele, df, variables):
    ok = df[variables + ["hier", "niveau"]].notna().all(axis=1)
    p = pd.Series(np.nan, index=df.index)
    p[ok] = df.loc[ok, "hier"] + modele.predict(df.loc[ok, variables]) * df.loc[ok, "niveau"]
    return p


# --- mesures -------------------------------------------------------------------------------------
def erreur_jour(df, col):
    return (np.abs(df[col] - df["conso"]) / df["conso"]).groupby(df["jour"]).mean() * 100


def criteres(df, col, juillet):
    """Les 5 criteres pour une colonne de prevision, zone par zone. juillet : memes colonnes, pour les marges."""
    res = {}
    for n in (1, 2, 3):
        z = df[df["zone"] == n].dropna(subset=[col, "conso", "hier"])
        j = juillet[juillet["zone"] == n].dropna(subset=[col, "conso"])
        marge = (np.abs(j["conso"] - j[col]) / j["niveau"]).groupby(j["datetime"].dt.hour).quantile(0.9)
        dedans = np.abs(z["conso"] - z[col]) <= z["datetime"].dt.hour.map(marge) * z["niveau"]
        complets = z.groupby("jour")["conso"].transform("size") == PAR_JOUR
        g = z[complets].groupby("jour")
        reel, h_reel = g["conso"].max(), g["conso"].idxmax().map(z["datetime"])
        h_prev = g[col].idxmax().map(z["datetime"])
        res[n] = {"erreur": float((np.abs(z[col] - z["conso"]) / z["conso"]).mean() * 100),
                  "pic": float((np.abs(g[col].max() - reel) / reel).mean() * 100),
                  "heure_1h": float(((h_prev - h_reel).abs() <= pd.Timedelta("1h")).mean() * 100),
                  "marge_90": float(dedans.mean() * 100),
                  "contre_veille": confiance(erreur_jour(z, col), erreur_jour(z, "hier"))}
    return res


def comparer(df, col, ref="actuel", zones=(1, 2, 3)):
    """Gain jour par jour de col sur ref (positif = col se trompe moins), par zone."""
    return {n: confiance(erreur_jour(df[df["zone"] == n].dropna(subset=[col, ref]), col),
                         erreur_jour(df[df["zone"] == n].dropna(subset=[col, ref]), ref)) for n in zones}


def regle(nom, tet, crit, crit_ref, villes_err=None):
    moy, moy_ref = (np.mean([c[n]["erreur"] for n in (1, 2, 3)]) for c in (crit, crit_ref))
    gains = comparer(tet, nom)
    pire = [n for n, g in gains.items() if g["intervalle_95"][1] < 0]
    ok = moy < moy_ref and not pire
    texte = f"erreur moyenne {moy:.2f} % contre {moy_ref:.2f} % ; zone prouvee pire : {pire or 'aucune'}"
    if villes_err is not None:
        tenues = int((villes_err[nom] <= villes_err["actuel"]).sum())
        ok = ok and tenues >= 8
        texte += f" ; autres villes : au moins aussi bon dans {tenues} zones sur {len(villes_err)}"
    return {"garde": bool(ok), "detail": texte, "gain_jour_par_jour": gains}


def afficher(nom, crit):
    print(f"   {nom:8s}", " | ".join(
        f"z{n} err {c['erreur']:4.1f} pic {c['pic']:3.1f} h1 {c['heure_1h']:3.0f} % marge {c['marge_90']:3.0f} %"
        for n, c in crit.items()))


# --- essais --------------------------------------------------------------------------------------
def main():
    debut = time.perf_counter()
    res = {}
    tet = tetouan()
    app = tet[tet["datetime"] < FEN["train_end"]]
    controle = tet["datetime"] >= DEBUT_CONTROLE
    juillet = (tet["datetime"] >= FEN["train_end"]) & (tet["datetime"] < FEN["test_end"])
    v = villes()
    v_app = v[(v["datetime"] < FIN_VILLES) & v["serie"].str.match("La|Bo")]
    v_test = v[v["datetime"] >= FIN_VILLES].copy()

    print("Apprentissage des candidats...")
    modeles = {"actuel": (entrainer(app, BASE), BASE), "A": (entrainer(app, BASE + CAL), BASE + CAL),
               "B": (entrainer(pd.concat([app, v_app]), BASE), BASE),
               "F1": (entrainer(app, BASE + METEO), BASE + METEO)}
    for nom, (m, var) in modeles.items():
        tet[nom] = prevoir(m, tet, var)
        if nom != "F1":
            v_test[nom] = prevoir(m, v_test, var)
    z3 = app[app["zone"] == 3]
    e = entrainer(z3, BASE)
    tet["E"] = tet["actuel"]
    tet.loc[tet["zone"] == 3, "E"] = prevoir(e, tet[tet["zone"] == 3], BASE)

    # verification : le modele actuel reappris donne les memes previsions que celui en service
    import joblib
    service = joblib.load("models/model.pkl")
    ecart_service = float((prevoir(service, tet[controle], BASE) - tet.loc[controle, "actuel"]).abs().max())
    print(f"   ecart max avec le modele en service : {ecart_service:.3f} kW")

    T_c, T_j = tet[controle], tet[juillet]
    crit = {nom: criteres(T_c, nom, T_j) for nom in ("actuel", "A", "B", "E", "F1")}
    villes_err = v_test.dropna(subset=["actuel", "A", "B", "hier"]).groupby("serie").apply(
        lambda s: pd.Series({c: float((np.abs(s[c] - s["conso"]) / s["conso"]).mean() * 100)
                             for c in ("actuel", "A", "B", "hier")}), include_groups=False)
    print("\nLES 5 CRITERES (Tetouan, sept.-dec. 2017) : erreur moyenne, erreur sur le pic, heure du pic a 1 h, marge a 90 %")
    for nom, c in crit.items():
        afficher(nom, c)

    print("\nDECISIONS")
    for nom in ("A", "B"):
        res[nom] = regle(nom, T_c, crit[nom], crit["actuel"], villes_err[[nom, "actuel"]])
    gain_e = comparer(T_c, "E", zones=(3,))[3]
    res["E"] = {"garde": bool(crit["E"][3]["erreur"] < crit["actuel"][3]["erreur"] and gain_e["intervalle_95"][1] >= 0),
                "detail": f"zone 3 : {crit['E'][3]['erreur']:.2f} % contre {crit['actuel'][3]['erreur']:.2f} %",
                "gain_jour_par_jour": {3: gain_e}}
    res["F1"] = {"garde": False, "detail": "limite haute seulement (meteo du jour inconnue a l'avance)",
                 "gain_jour_par_jour": comparer(T_c, "F1")}
    for nom in ("A", "B", "E", "F1"):
        g = res[nom]["gain_jour_par_jour"]
        print(f"   {nom:3s} {'GARDE' if res[nom]['garde'] else 'rejete'} : {res[nom]['detail']}")
        for n, x in g.items():
            print(f"        zone {n} : gain {x['gain_points']:+.2f} point, a 95 % entre {x['intervalle_95'][0]:+.2f} et {x['intervalle_95'][1]:+.2f}")
    print("\n   Autres villes, sept. 2023 a mai 2024 (erreur moyenne %) :")
    print(villes_err.round(1).to_string())

    # A et B sur les jours speciaux (information)
    speciaux = T_c[(T_c["ferie"] == 1) | (T_c["veille_ferie"] == 1)]
    vs = v_test.dropna(subset=["actuel", "A"])
    ram = vs[vs["ramadan"] + vs["veille_ramadan"] > 0]
    info = {nom: {"feries_tetouan": float((np.abs(speciaux[nom] - speciaux["conso"]) / speciaux["conso"]).mean() * 100),
                  "ramadan_villes": float((np.abs(ram[nom] - ram["conso"]) / ram["conso"]).mean() * 100)}
            for nom in ("actuel", "A")}
    print(f"\n   Jours feries et lendemains a Tetouan ({speciaux['jour'].nunique()} jours) : actuel "
          f"{info['actuel']['feries_tetouan']:.1f} %, A {info['A']['feries_tetouan']:.1f} %")
    print(f"   Ramadan dans les autres villes ({ram['jour'].nunique()} jours) : actuel "
          f"{info['actuel']['ramadan_villes']:.1f} %, A {info['A']['ramadan_villes']:.1f} %")
    res["A"]["jours_speciaux"] = info
    foum = villes_err[villes_err.index.str.startswith("Foum")]
    res["B"]["foum_el_oued_jamais_vue"] = f"{int((foum['B'] <= foum['actuel']).sum())} zones sur {len(foum)} au moins aussi bonnes"
    print(f"   B a Foum El Oued (ville jamais vue) : {res['B']['foum_el_oued_jamais_vue']}")

    # --- C : plusieurs jours a l'avance ---
    print("\nC - PLUSIEURS JOURS A L'AVANCE (erreur moyenne %, sept.-dec. 2017)")
    res["C"] = {}
    for h in range(2, 8):
        th = tetouan(h)
        m = entrainer(th[th["datetime"] < FEN["train_end"]], BASE)
        th["prev"] = prevoir(m, th, BASE)
        c = th[th["datetime"] >= DEBUT_CONTROLE].dropna(subset=["prev", "hier", "semaine"])
        lig = {}
        for n in (1, 2, 3):
            z = c[c["zone"] == n]
            e = {k: float((np.abs(z[k] - z["conso"]) / z["conso"]).mean() * 100) for k in ("prev", "hier", "semaine")}
            lig[n] = {"modele": e["prev"], "dernier_jour": e["hier"], "semaine_passee": e["semaine"],
                      "mieux": e["prev"] < min(e["hier"], e["semaine"])}
        garde = sum(l["mieux"] for l in lig.values()) >= 2
        res["C"][f"J+{h}"] = {"garde": garde, "zones": lig}
        print(f"   J+{h} : " + " | ".join(f"z{n} {l['modele']:4.1f} (dernier jour {l['dernier_jour']:4.1f}, semaine {l['semaine_passee']:4.1f})"
                                       for n, l in lig.items()) + f"  -> {'GARDE' if garde else 'rejete'}")

    # --- D : la veille manque ---
    print("\nD - LA VEILLE MANQUE (erreur moyenne %, sept.-dec. 2017)")
    t2 = tetouan(2)
    m2 = entrainer(t2[t2["datetime"] < FEN["train_end"]], BASE)
    t2["J+2"] = prevoir(m2, t2, BASE)
    tt = tetouan(trou=True)
    tt["recopie"] = prevoir(modeles["actuel"][0], tt, BASE)
    d = {}
    for n in (1, 2, 3):
        a = t2[(t2["zone"] == n) & (t2["datetime"] >= DEBUT_CONTROLE)].dropna(subset=["J+2"])
        b = tt[(tt["zone"] == n) & (tt["datetime"] >= DEBUT_CONTROLE)].dropna(subset=["recopie"])
        e = lambda x, k: float((np.abs(x[k] - x["conso"]) / x["conso"]).mean() * 100)  # noqa: E731
        d[n] = {"complet": crit["actuel"][n]["erreur"], "modele_J2": e(a, "J+2"), "recopie": e(b, "recopie"),
                "copier_dernier_jour": e(a, "hier")}
    meilleure = min(("modele_J2", "recopie"), key=lambda k: np.mean([d[n][k] for n in d]))
    garde = sum(d[n][meilleure] < d[n]["copier_dernier_jour"] for n in d) >= 2
    res["D"] = {"garde": garde, "solution": meilleure, "zones": d}
    for n, x in d.items():
        print(f"   zone {n} : complet {x['complet']:4.1f} | veille manquante : modele J+2 {x['modele_J2']:4.1f}, "
              f"recopie {x['recopie']:4.1f}, copier le dernier jour {x['copier_dernier_jour']:4.1f}")
    print(f"   -> meilleure solution : {meilleure}, {'GARDE' if garde else 'rejete'}")

    res["criteres"] = {k: {str(n): {a: b for a, b in z.items()} for n, z in c.items()} for k, c in crit.items()}
    res["autres_villes"] = villes_err.round(2).to_dict()
    res["ecart_avec_service_kw"] = ecart_service
    Path("reports/essai_ameliorations.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str),
                                                        encoding="utf-8")
    print(f"\nTermine en {time.perf_counter() - debut:.0f} s -> reports/essai_ameliorations.json")


if __name__ == "__main__":
    sys.exit(main())
