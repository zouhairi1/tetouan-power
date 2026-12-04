// Toute la communication avec l'API est ici, et nulle part ailleurs.
import { API } from './config';

export class ErreurService extends Error {}

const MESSAGES = {
  401: "L'application n'est pas autorisée.",
  404: "Cette journée n'est pas disponible.",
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

// Les donnees datent d'aout 2017 : le 4 du mois, on rejoue le 4 aout 2017.
export const jourRejoue = () => `2017-08-${String(new Date().getDate()).padStart(2, '0')}`;

export const prevoirJournee = () => appeler('/v1/journee', { jour: jourRejoue() });

export const prevoirInstant = (jour, heure, meteo) => appeler('/v1/predict', {
  horodatage: `${jour}T${heure}:00`,
  temperature: meteo.temperature,
  humidity: meteo.humidite,
  wind_speed: meteo.vent,
  general_diffuse_flows: meteo.rayonnement,
  diffuse_flows: meteo.rayonnement_diffus,
});
