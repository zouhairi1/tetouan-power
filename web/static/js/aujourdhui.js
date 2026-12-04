import { indexPic, lireJson, tracer } from './courbe.js';

const j = lireJson('journee');
const heures = j.points.map((p) => p.heure);
const prevu = j.points.map((p) => p.prevision_kw);
const reel = j.points.map((p) => p.reel_kw);
const nuit = j.points.map((p) => p.rayonnement < 5);
const pic = indexPic(prevu);

function maintenant() {
  const [h, m] = new Intl.DateTimeFormat('fr-FR', { timeZone: 'Africa/Casablanca', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .format(new Date()).split(':').map(Number);
  return { index: h * 6 + Math.floor(m / 10), minutes: h * 60 + m };
}

// En direct : la consommation n'est connue que jusqu'a l'heure actuelle, la prevision couvre la suite
function afficher() {
  const direct = document.querySelector('[name=vue]:checked')?.value === 'direct';
  const t = maintenant();
  document.querySelector('main').classList.toggle('en-direct', direct);
  tracer(document.getElementById('consommation'), {
    heures, nuit, pic, marge: j.marge_kw, hauteur: 420, unite: 'kW', pas: 10000,
    domaine: reel,   // meme echelle dans les deux vues
    maintenant: direct ? t.index : undefined,
    series: [
      { nom: 'prévus', valeurs: prevu, couleur: '#00855f' },
      { nom: 'mesurés', valeurs: direct ? reel.map((v, i) => (i <= t.index ? v : null)) : reel, couleur: '#14302a', epaisseur: 2 },
    ],
  });
  const d = pic * 10 - t.minutes, a = Math.abs(d);
  const duree = a >= 60 ? `${Math.floor(a / 60)} h ${String(a % 60).padStart(2, '0')}` : `${a} min`;
  document.getElementById('delai').textContent = !direct ? '' : d > 0 ? `, dans ${duree}` : `, il y a ${duree}`;
}

document.querySelectorAll('[name=vue]').forEach((e) => e.addEventListener('change', afficher));
document.querySelector('.jours select').addEventListener('change', (e) => e.target.form.requestSubmit());
afficher();
setInterval(afficher, 60000);

tracer(document.getElementById('temperature'), {
  heures, nuit, hauteur: 220, unite: '°C', pas: 5,
  series: [{ nom: '', valeurs: j.points.map((p) => p.temperature), couleur: '#50665e', epaisseur: 2 }],
});
