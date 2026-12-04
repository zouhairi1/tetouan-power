// Memes couleurs que le site web (web/static/css/site.css) : le safran est reserve au pic.
export const couleurs = {
  chaux: '#f4f7f4', surface: '#ffffff', encre: '#14302a', encreDouce: '#50665e', filet: '#d5dfd8',
  zellige: '#00855f', profond: '#0b3b31', surVert: '#c3d9d0', safran: '#f0a020', nuit: '#e8eeea',
};
export const polices = { titre: 'RedHatDisplay', texte: 'RedHatText', fort: 'RedHatTextSemi' };
export const nombre = (n) => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
export const heureFr = (h) => h.replace(':', ' h ');
