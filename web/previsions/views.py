import csv
from datetime import date, timedelta

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic import ListView

from .forms import FiltreForm, MeteoForm, PrevisionForm
from .models import Prevision
from .services import ECARTS, JourneeInconnue, ServiceIndisponible, jour_rejoue, prevoir_journee, resumer


def lire_jour(request):
    try:
        return date.fromisoformat(request.GET.get("jour", ""))
    except ValueError:
        return jour_rejoue()


class PageJournee(View):
    """Base des pages qui affichent une journee : charge la courbe, gere l'API absente et les dates inconnues."""

    template_name = None
    nom_url = None

    def get(self, request):
        jour = lire_jour(request)
        try:
            journee = prevoir_journee(jour)
        except JourneeInconnue:
            messages.warning(request, "Cette journée n'est pas disponible. Les données couvrent août 2017.")
            return redirect(self.nom_url)
        except ServiceIndisponible as e:
            return render(request, "previsions/indisponible.html", {"message": e}, status=503)
        return render(request, self.template_name, self.contexte(request, jour, journee))

    def contexte(self, request, jour, journee):
        premier, dernier = (date.fromisoformat(journee[c]) for c in ("premier_jour", "dernier_jour"))
        return {"jour": jour, "journee": journee, "prevu": resumer(journee["points"], "prevision_kw"),
                "veille": jour - timedelta(1) if jour > premier else None,
                "lendemain": jour + timedelta(1) if jour < dernier else None,
                "jours": [premier + timedelta(i) for i in range((dernier - premier).days + 1)]}


class Aujourdhui(PageJournee):
    template_name = "previsions/aujourdhui.html"
    nom_url = "aujourdhui"

    def contexte(self, request, jour, journee):
        c = super().contexte(request, jour, journee)
        reel = resumer(journee["points"], "reel_kw")
        temperatures = [p["temperature"] for p in journee["points"]]
        return {**c, "reel": reel, "direct": jour == jour_rejoue(),
                "ecarts": {k: c["prevu"][k] - reel[k] for k in ("pic_kw", "creux_kw", "energie_mwh")},
                "t_min": min(temperatures), "t_max": max(temperatures)}


class Simulateur(PageJournee):
    template_name = "previsions/simulateur.html"
    nom_url = "simulateur"

    def contexte(self, request, jour, journee):
        form = MeteoForm({"jour": jour, **{c: request.GET.get(c, 0) for c in ECARTS}})
        valeurs = form.cleaned_data if form.is_valid() else dict.fromkeys(ECARTS, 0)
        reglages = [
            {"nom": "ecart_temperature", "titre": "Température", "unite": "°C", "min": -10, "max": 10, "pas": 1},
            {"nom": "ecart_humidite", "titre": "Humidité", "unite": "points", "min": -40, "max": 40, "pas": 5},
            {"nom": "ecart_vent", "titre": "Vent", "unite": "m/s", "min": -5, "max": 10, "pas": 1},
        ]
        for r in reglages:
            r["valeur"] = valeurs[r["nom"]] or 0
        return {**super().contexte(request, jour, journee), "reglages": reglages}


def calculer(request):
    """Appele par le simulateur a chaque reglage : la cle de l'API reste sur le serveur."""
    form = MeteoForm(request.GET)
    if not form.is_valid():
        return JsonResponse({"erreur": "Réglage hors limites."}, status=422)
    try:
        journee = prevoir_journee(**form.cleaned_data)
    except JourneeInconnue:
        return JsonResponse({"erreur": "Journée inconnue."}, status=404)
    except ServiceIndisponible as e:
        return JsonResponse({"erreur": str(e)}, status=503)
    return JsonResponse({"points": journee["points"], "resume": resumer(journee["points"], "prevision_kw")})


class Enregistrer(View):
    http_method_names = ["post"]

    def post(self, request):
        form = PrevisionForm(request.POST)
        if not form.is_valid():
            messages.error(request, "La prévision n'a pas été enregistrée : vérifiez le nom et les réglages.")
            return redirect("historique")
        try:                                             # recalcul cote serveur : on ne croit pas le navigateur
            journee = prevoir_journee(**{c: form.cleaned_data[c] for c in ("jour", *ECARTS)})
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
    reponse.write("\ufeff")
    w = csv.writer(reponse, delimiter=";")
    w.writerow(["enregistree_le", "nom", "journee", "ecart_temperature", "ecart_humidite", "ecart_vent",
                "pic_kw", "pic_heure", "version_modele", "reference_api", "auteur"])
    for p in FiltreForm(request.GET).filtrer(Prevision.objects.select_related("auteur")):
        nom = f"'{p.nom}" if p.nom[0] in "=+-@" else p.nom     # sinon Excel l'executerait comme une formule
        w.writerow([f"{p.creee_le:%Y-%m-%d %H:%M}", nom, p.jour, p.ecart_temperature, p.ecart_humidite,
                    p.ecart_vent, p.pic_kw, p.pic_heure, p.version_modele, p.id_requete, p.auteur])
    return reponse
