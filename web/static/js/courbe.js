// Courbe de 24 h en SVG, sans bibliotheque : le site fonctionne sans internet.
const NS = 'http://www.w3.org/2000/svg';
export const nombre = (n) => Math.round(n).toLocaleString('fr-FR').replace(/ /g, ' ');
export const indexPic = (v) => v.indexOf(Math.max(...v));
// Graduations rondes (1, 2 ou 5 × 10^n), quelle que soit la taille du reseau
export function pasRond(valeurs) {
  const brut = (Math.max(...valeurs) - Math.min(...valeurs) || 1) / 4, p = 10 ** Math.floor(Math.log10(brut));
  return p * [1, 2, 5, 10].find((k) => k * p >= brut);
}
// Changer la zone ou la journee recharge la page tout de suite
export const suivreChoix = () => document.querySelectorAll('.jours select').forEach((e) => e.addEventListener('change', () => e.form.submit()));
export const lireJson = (id) => JSON.parse(document.getElementById(id).textContent);

function svg(nom, attributs, parent, texte) {
  const e = document.createElementNS(NS, nom);
  for (const [k, v] of Object.entries(attributs)) e.setAttribute(k, v);
  if (texte !== undefined) e.textContent = texte;
  parent.append(e);
  return e;
}

// Etoile a huit branches des zelliges : deux carres superposes
function etoile(x, y, r) {
  return Array.from({ length: 16 }, (_, i) => {
    const a = (i * Math.PI) / 8, d = i % 2 ? r * 0.765 : r;
    return `${(x + d * Math.sin(a)).toFixed(1)},${(y - d * Math.cos(a)).toFixed(1)}`;
  }).join(' ');
}

const chemin = (pts) => pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('');

// o : { heures, series: [{ nom, valeurs, couleur }], marge (une par heure affichee), domaine, pic, maintenant, hauteur, unite }
export function tracer(boite, o) {
  boite._options = o;
  if (!boite._pret) {
    boite._pret = true;
    boite.tabIndex = 0;
    boite.setAttribute('role', 'group');
    new ResizeObserver(() => dessiner(boite)).observe(boite);
    boite.addEventListener('pointermove', (e) => {
      const g = boite._geo;
      montrer(boite, Math.round(((e.clientX - boite.getBoundingClientRect().left - g.gauche) / g.largeur) * (g.n - 1)));
    });
    boite.addEventListener('pointerleave', () => montrer(boite, null));
    boite.addEventListener('blur', () => montrer(boite, null));
    boite.addEventListener('keydown', (e) => {
      const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!d) return;
      e.preventDefault();
      montrer(boite, (boite._i ?? 72) + d);
    });
  }
  dessiner(boite);
}

function dessiner(boite) {
  const o = boite._options, L = boite.clientWidth, H = o.hauteur, n = o.heures.length;
  if (!L) return;
  const m = { h: 28, d: 12, b: 30, g: o.unite === 'kW' ? 66 : 34 };
  const largeur = L - m.g - m.d, hauteur = H - m.h - m.b;
  const valeurs = [...o.series.flatMap((s) => s.valeurs), ...(o.domaine ?? [])].filter((v) => v !== null);
  const ecart = (i) => o.marge?.[i] ?? 0;
  valeurs.push(...o.series[0].valeurs.flatMap((v, i) => [v - ecart(i), v + ecart(i)]));
  const pas = pasRond(valeurs);
  const bas = Math.floor(Math.min(...valeurs) / pas) * pas;
  const haut = Math.ceil(Math.max(...valeurs) / pas) * pas;
  const x = (i) => m.g + (i / (n - 1)) * largeur;
  const y = (v) => m.h + (1 - (v - bas) / (haut - bas)) * hauteur;

  boite.querySelector('svg')?.remove();
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('height', H);
  s.setAttribute('aria-hidden', 'true');
  boite.prepend(s);

  for (let v = bas; v <= haut; v += pas) {
    svg('line', { x1: m.g, x2: L - m.d, y1: y(v), y2: y(v), stroke: '#d5dfd8' }, s);
    svg('text', { x: m.g - 10, y: y(v) + 5, 'text-anchor': 'end' }, s, nombre(v));
  }
  svg('text', { x: 0, y: 12 }, s, o.unite);
  for (let h = 0; h <= 24; h += L < 520 ? 6 : 3) {
    svg('text', { x: m.g + (h / 24) * largeur, y: H - 6, 'text-anchor': h === 0 ? 'start' : h === 24 ? 'end' : 'middle' }, s, `${h} h`);
  }
  if (o.marge) {
    const v = o.series[0].valeurs;
    const tour = [...v.map((k, i) => [x(i), y(k + ecart(i))]), ...v.map((k, i) => [x(i), y(k - ecart(i))]).reverse()];
    svg('path', { d: `${chemin(tour)}Z`, fill: '#00855f', 'fill-opacity': 0.14 }, s);
  }
  for (const serie of [...o.series].reverse()) {   // la premiere serie passe au-dessus
    const pts = serie.valeurs.map((v, i) => (v === null ? null : [x(i), y(v)])).filter(Boolean);
    svg('path', { d: chemin(pts), fill: 'none', stroke: serie.couleur, 'stroke-width': serie.epaisseur ?? 2.5, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, s);
  }
  if (o.maintenant !== undefined) {
    const px = x(o.maintenant), fin = px > L - 150;
    svg('line', { x1: px, x2: px, y1: m.h, y2: H - m.b, stroke: '#14302a' }, s);
    svg('text', { x: px + (fin ? -8 : 8), y: H - m.b - 10, 'text-anchor': fin ? 'end' : 'start', class: 'repere' }, s, `Maintenant, ${o.heures[o.maintenant]}`);
  }
  if (o.pic !== undefined) {
    const px = x(o.pic), py = y(o.series[0].valeurs[o.pic]), fin = px > L - 60;
    svg('polygon', { points: etoile(px, py, 13), fill: '#f0a020', stroke: '#f4f7f4', 'stroke-width': 2 }, s);
    svg('text', { x: fin ? L - m.d : px, y: py + 38, 'text-anchor': fin ? 'end' : 'middle', class: 'repere' }, s, `Pic ${o.heures[o.pic]}`);
  }
  boite._curseur = svg('line', { y1: m.h, y2: H - m.b, stroke: '#14302a', visibility: 'hidden' }, s);
  boite._geo = { gauche: m.g, largeur, n, x };
}

function montrer(boite, vise) {
  let bulle = boite.querySelector('.bulle');
  if (!bulle) {
    bulle = document.createElement('div');
    bulle.className = 'bulle';
    bulle.setAttribute('aria-live', 'polite');
    boite.append(bulle);
  }
  const cache = vise === null;
  bulle.style.visibility = cache ? 'hidden' : 'visible';
  boite._curseur.setAttribute('visibility', cache ? 'hidden' : 'visible');
  if (cache) return;
  const { n, x } = boite._geo, o = boite._options;
  const i = Math.max(0, Math.min(n - 1, vise));
  boite._i = i;
  boite._curseur.setAttribute('x1', x(i));
  boite._curseur.setAttribute('x2', x(i));
  bulle.replaceChildren(o.heures[i]);
  for (const s of o.series) {
    if (s.valeurs[i] === null) continue;
    const ligne = document.createElement('div'), trait = document.createElement('i'), val = document.createElement('b');
    trait.style.borderColor = s.couleur;
    val.textContent = `${o.unite === 'kW' ? nombre(s.valeurs[i]) : s.valeurs[i].toLocaleString('fr-FR')} ${o.unite}`;
    ligne.append(trait, val, s.nom);
    bulle.append(ligne);
  }
  const deborde = x(i) + 14 + bulle.offsetWidth > boite.clientWidth;
  bulle.style.transform = `translate(${Math.max(0, deborde ? x(i) - bulle.offsetWidth - 14 : x(i) + 14)}px, 30px)`;
}
