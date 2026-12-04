import csv
from datetime import date, timedelta

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import ListView

from .forms import FiltreForm, PrevisionForm, ScenarioForm
from .models import Prevision, Zone
from .services import JourneeInconnue, ServiceIndisponible, prevoir_journee, resumer

JOURS_PROPOSES = 62                                      # deux mois dans la liste des journees


def lire_jour(request):
    try:
        return date.fromisoformat(request.GET.get("jour", ""))
    except ValueError:
        return None                                      # l'API choisit la journee en cours


class PageJournee(View):
    """Base des pages qui affichent une journee : charge la courbe, gere l'API absente et les dates inconnues."""

    template_name = None
    nom_url = None
    en_cours = False                                     # corriger la suite de la journee avec les mesures recues ?

    def get(self, request):
        zone = request.GET.get("zone")
        zone = zone if zone in Zone.values else Zone.VILLE.value
        jour = lire_jour(request)
        try:
            journee = prevoir_journee(zone, jour, en_cours=self.en_cours)
            if self.en_cours and journee["jour"] != journee["jour_courant"]:
                journee = prevoir_journee(zone, jour)    # journee passee : la prevision faite a minuit
        except JourneeInconnue:
            messages.warning(request, "Cette journée ne peut pas être prévue. Choisissez-en une dans la liste.")
            return redirect(self.nom_url)
        except ServiceIndisponible as e:
            return render(request, "previsions/indisponible.html", {"message": e}, status=503)
        return render(request, self.template_name, self.contexte(request, journee))

    def contexte(self, request, journee):
        jour, premier, dernier = (date.fromisoformat(journee[c]) for c in ("jour", "premier_jour", "dernier_jour"))
        debut = max(premier, min(jour, dernier - timedelta(JOURS_PROPOSES - 1)))
        return {"jour": jour, "journee": journee, "zones": Zone.choices, "zone": journee["zone"],
                "nom_zone": Zone(journee["zone"]).label,
                "veille": jour - timedelta(1) if jour > premier else None,
                "lendemain": jour + timedelta(1) if jour < dernier else None,
                "jours": [debut + timedelta(i) for i in range(min((dernier - debut).days + 1, 400))]}


class Aujourdhui(PageJournee):
    template_name = "previsions/aujourdhui.html"
    nom_url = "aujourdhui"
    en_cours = True

    def contexte(self, request, journee):
        prevu, reel = resumer(journee["points"], "actuelle_kw"), resumer(journee["points"], "reel_kw")
        pics = [{**p, "nom": Zone(p["zone"]).label} for p in journee["pics"]]
        return {**super().contexte(request, journee), "prevu": prevu, "reel": reel, "pics": pics,
                "direct": journee["jour"] == journee["jour_courant"],
                "ecarts": reel and {k: prevu[k] - reel[k] for k in ("pic_kw", "creux_kw", "energie_mwh")}}


class Simulateur(PageJournee):
    template_name = "previsions/simulateur.html"
    nom_url = "simulateur"

    def contexte(self, request, journee):
        c = super().contexte(request, journee)
        form = ScenarioForm({**request.GET.dict(), "jour": c["jour"], "zone": c["zone"],
                             "ecart_hier": request.GET.get("ecart_hier", 0)})
        reglages = form.cleaned_data if form.is_valid() else {"ecart_hier": 0, "jour_ferie": False}
        return {**c, "reglages": reglages, "prevu": resumer(journee["points"], "prevision_kw")}


def calculer(request):
    """Appele par le simulateur a chaque reglage : la cle de l'API reste sur le serveur."""
    form = ScenarioForm(request.GET)
    if not form.is_valid():
        return JsonResponse({"erreur": "Réglage hors limites."}, status=422)
    try:
        journee = prevoir_journee(**form.cleaned_data)
    except JourneeInconnue:
        return JsonResponse({"erreur": "Journée inconnue."}, status=404)
    except ServiceIndisponible as e:
        return JsonResponse({"erreur": str(e)}, status=503)
    return JsonResponse({"points": journee["points"]})


class Enregistrer(View):
    http_method_names = ["post"]

    def post(self, request):
        form = PrevisionForm(request.POST)
        if not form.is_valid():
            messages.error(request, "La prévision n'a pas été enregistrée : vérifiez le nom et les réglages.")
            return redirect("historique")
        try:                                             # recalcul cote serveur : on ne croit pas le navigateur
            journee = prevoir_journee(**{c: v for c, v in form.cleaned_data.items() if c != "nom"})
        except (ServiceIndisponible, JourneeInconnue):
            messages.error(request, "La prévision n'a pas été enregistrée : l'API ne répond pas.")
            return redirect("historique")
        p, pic = form.save(commit=False), resumer(journee["points"], "prevision_kw")
        p.auteur, p.pic_kw, p.pic_heure = request.user, pic["pic_kw"], pic["pic_heure"]
        p.version_modele, p.id_requete = journee["version_modele"], journee["id_requete"]
        p.save()
        messages.success(request, f"« {p.nom} » est enregistrée.")
        return redirect("historique")


class Historique(ListView):
    template_name = "previsions/historique.html"
    context_object_name = "previsions"
    paginate_by = 15

    def get_queryset(self):
        self.filtre = FiltreForm(self.request.GET)
        return self.filtre.filtrer(Prevision.objects.select_related("auteur"))

    def get_context_data(self, **kwargs):
        parametres = self.request.GET.copy()
        parametres.pop("page", None)
        return super().get_context_data(filtre=self.filtre, parametres=parametres.urlencode(), **kwargs)


def exporter(request):
    """Le meme filtre que la page, en CSV lisible par Excel."""
    reponse = HttpResponse(content_type="text/csv; charset=utf-8",
                           headers={"Content-Disposition": 'attachment; filename="previsions-tetouan.csv"'})
    reponse.write("﻿")
    w = csv.writer(reponse, delimiter=";")
    w.writerow(["enregistree_le", "nom", "zone", "journee", "ecart_hier_pourcent", "jour_ferie",
                "pic_kw", "pic_heure", "version_modele", "reference_api", "auteur"])
    for p in FiltreForm(request.GET).filtrer(Prevision.objects.select_related("auteur")):
        nom = f"'{p.nom}" if p.nom[0] in "=+-@" else p.nom     # sinon Excel l'executerait comme une formule
        w.writerow([f"{p.creee_le:%Y-%m-%d %H:%M}", nom, p.get_zone_display(), p.jour, p.ecart_hier,
                    "oui" if p.jour_ferie else "non", p.pic_kw, p.pic_heure, p.version_modele, p.id_requete, p.auteur])
    return reponse
