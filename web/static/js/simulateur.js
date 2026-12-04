import { indexPic, lireJson, nombre, tracer } from './courbe.js';

const j = lireJson('journee');
const heures = j.points.map((p) => p.heure);
const base = j.points.map((p) => p.prevision_kw);
const nuit = j.points.map((p) => p.rayonnement < 5);
const form = document.getElementById('reglages');
const boite = document.getElementById('scenario');
const titre = document.getElementById('titre');
const detail = document.getElementById('detail');
const curseurs = [...form.querySelectorAll('input[type=range]')];
let demande;

const signe = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + nombre(Math.abs(n));
const inchange = () => curseurs.every((c) => Number(c.value) === 0);

function dessiner(valeurs) {
  tracer(boite, {
    heures, nuit, hauteur: 420, unite: 'kW', pas: 10000, pic: indexPic(valeurs),
    series: [
      { nom: 'avec vos réglages', valeurs, couleur: '#00855f' },
      { nom: 'météo du jour', valeurs: base, couleur: '#14302a', epaisseur: 1.5 },
    ],
  });
  const i = indexPic(valeurs), ecart = valeurs[i] - Math.max(...base);
  titre.textContent = `Pic de ${nombre(valeurs[i])} kW à ${heures[i].replace(':', ' h ')}`;
  if (inchange()) detail.textContent = 'Changez la météo pour voir la courbe évoluer.';
  else if (Math.abs(ecart) < 1) detail.textContent = 'Le même pic qu’avec la météo du jour.';
  else detail.textContent = `${signe(ecart)} kW par rapport à la météo du jour.`;
}

// Affiche les reglages et les recopie dans le formulaire d'enregistrement
function libelles() {
  curseurs.forEach((c) => {
    c.parentElement.querySelector('output').textContent = `${signe(Number(c.value))} ${c.dataset.unite}`;
    document.querySelector(`#garder [name=${c.name}]`).value = c.value;
  });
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

curseurs.forEach((c) => {
  c.addEventListener('input', libelles);
  c.addEventListener('change', calculer);
});
document.getElementById('zero').addEventListener('click', () => {
  demande?.abort();
  boite.classList.remove('attente');
  curseurs.forEach((c) => { c.value = 0; });
  libelles();
  dessiner(base);
});
document.querySelector('.jours select').addEventListener('change', (e) => e.target.form.requestSubmit());
libelles();
dessiner(base);
if (!inchange()) calculer();
