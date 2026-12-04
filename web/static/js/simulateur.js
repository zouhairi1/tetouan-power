import { indexPic, lireJson, nombre, suivreChoix, tracer } from './courbe.js';

const j = lireJson('journee');
const heures = j.points.map((p) => p.heure);
const base = j.points.map((p) => p.prevision_kw);
const form = document.getElementById('reglages');
const garder = document.getElementById('garder');
const boite = document.getElementById('scenario');
const titre = document.getElementById('titre');
const detail = document.getElementById('detail');
const curseur = form.elements.ecart_hier;
const ferie = form.elements.jour_ferie;
let demande;

const signe = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + nombre(Math.abs(n));
const inchange = () => Number(curseur.value) === 0 && !ferie.checked;

function dessiner(valeurs) {
  const i = indexPic(valeurs), ecart = valeurs[i] - Math.max(...base);
  tracer(boite, {
    heures, hauteur: 420, unite: 'kW', pic: i,
    series: [
      { nom: 'avec vos hypothèses', valeurs, couleur: '#00855f' },
      { nom: 'journée normale', valeurs: base, couleur: '#14302a', epaisseur: 1.5 },
    ],
  });
  titre.textContent = `Pic de ${nombre(valeurs[i])} kW à ${heures[i].replace(':', ' h ')}`;
  detail.textContent = inchange() ? 'Changez une hypothèse pour voir la courbe évoluer.' : `${signe(ecart)} kW par rapport à une journée normale.`;
}

// Affiche les reglages et les recopie dans le formulaire d'enregistrement
function libelles() {
  form.querySelector('output').textContent = `${signe(Number(curseur.value))} %`;
  garder.elements.ecart_hier.value = curseur.value;
  garder.elements.jour_ferie.checked = ferie.checked;
}

async function calculer() {
  libelles();
  demande?.abort();
  demande = new AbortController();
  boite.classList.add('attente');
  try {
    const r = await fetch(`${form.action}?${new URLSearchParams(new FormData(form))}`, { signal: demande.signal });
    const d = await r.json();
    if (!r.ok) throw new Error(d.erreur);
    dessiner(d.points.map((p) => p.prevision_kw));
  } catch (e) {
    if (e.name === 'AbortError') return;
    detail.textContent = e.message;
  }
  boite.classList.remove('attente');
}

curseur.addEventListener('input', libelles);
curseur.addEventListener('change', calculer);
ferie.addEventListener('change', calculer);
document.getElementById('zero').addEventListener('click', () => {
  demande?.abort();
  boite.classList.remove('attente');
  curseur.value = 0;
  ferie.checked = false;
  libelles();
  dessiner(base);
});
suivreChoix();
libelles();
dessiner(base);
if (!inchange()) calculer();
