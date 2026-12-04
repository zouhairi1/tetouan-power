import { indexPic, lireJson, nombre, suivreChoix, tracer } from './courbe.js';

const j = lireJson('journee');
const boite = document.getElementById('consommation');
const heures = j.points.map((p) => p.heure);
const serie = (champ) => j.points.map((p) => p[champ]);
const reel = serie('reel_kw'), marge = serie('marge_kw');

function maintenant() {
  const [h, m] = new Intl.DateTimeFormat('fr-FR', { timeZone: 'Africa/Casablanca', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    .format(new Date()).split(':').map(Number);
  return { index: h * 6 + Math.floor(m / 10), minutes: h * 60 + m };
}

// En direct : les mesures s'arretent a l'heure actuelle et la prevision de la suite est corrigee avec elles.
// Journee complete : la prevision faite a minuit, comparee a toute la journee.
function afficher() {
  const vue = document.querySelector('[name=vue]:checked')?.value;
  const direct = Boolean(boite.dataset.direct) && vue !== 'complete';
  const t = maintenant();
  const prevu = serie(direct ? 'actuelle_kw' : 'prevision_kw');
  const pic = indexPic(prevu);
  document.querySelector('main').classList.toggle('en-direct', direct || reel.includes(null));
  tracer(boite, {
    heures, pic, marge, hauteur: 420, unite: 'kW',
    domaine: reel.filter((v) => v !== null),   // meme echelle dans les deux vues
    maintenant: direct ? t.index : undefined,
    series: [
      { nom: 'prévus', valeurs: prevu, couleur: '#00855f' },
      { nom: 'mesurés', valeurs: direct ? reel.map((v, i) => (i <= t.index ? v : null)) : reel, couleur: '#14302a', epaisseur: 2 },
    ],
  });
  const d = pic * 10 - t.minutes, a = Math.abs(d);
  const duree = a >= 60 ? `${Math.floor(a / 60)} h ${String(a % 60).padStart(2, '0')}` : `${a} min`;
  const delai = !direct ? '' : d > 0 ? `, dans ${duree}` : `, il y a ${duree}`;
  document.getElementById('titre').textContent = `Pic prévu à ${heures[pic].replace(':', ' h ')}`;
  document.getElementById('detail').textContent = `${nombre(prevu[pic])} kW, ${boite.dataset.zone}${delai}`;
}

document.querySelectorAll('[name=vue]').forEach((e) => e.addEventListener('change', afficher));
suivreChoix();
afficher();
setInterval(afficher, 60000);
// Nouvelles mesures toutes les 10 minutes : on recharge, sauf si l'operateur est en train d'ecrire
if (boite.dataset.direct) setInterval(() => { if (document.activeElement?.tagName !== 'INPUT') window.location.reload(); }, 600000);
