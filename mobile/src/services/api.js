// Toute la communication avec l'API est ici, et nulle part ailleurs.
import { API } from './config';

export class ErreurService extends Error {}

const MESSAGES = {
  401: "L'application n'est pas autorisée.",
  404: "Cette journée n'est pas disponible.",
  409: 'Il faut 7 jours de mesures sans interruption.',
  422: 'Ces valeurs sont hors limites.',
  429: 'Trop de demandes. Patientez une minute.',
};

async function appeler(route, corps, delaiMs = 8000) {
  const controle = new AbortController();
  const minuteur = setTimeout(() => controle.abort(), delaiMs);
  let r;
  try {
    r = await fetch(`${API.url}${route}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-API-Key': API.cle },
      body: JSON.stringify(corps),
      signal: controle.signal,
    });
  } catch (e) {
    throw new ErreurService(e.name === 'AbortError' ? 'Le service ne répond pas.' : 'Pas de connexion au service.');
  } finally {
    clearTimeout(minuteur);
  }
  if (!r.ok) throw new ErreurService(MESSAGES[r.status] ?? `Erreur du service (${r.status}).`);
  return r.json();
}

const heureActuelle = () => new Date().toTimeString().slice(0, 5);

// La journee en cours : la suite est corrigee avec les mesures deja recues.
export const prevoirJournee = (zone) => appeler('/v2/journee', { zone, maintenant: heureActuelle() });

export const prevoirScenario = (zone, jour, ecart_hier, jour_ferie) => appeler('/v2/journee', { zone, jour, ecart_hier, jour_ferie });
