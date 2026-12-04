// Meteo actuelle de Tetouan (Open-Meteo, gratuit et sans cle).
// Le vent n'est pas repris : il ne ressemble pas aux mesures de 2017 qui ont servi a l'apprentissage.
import { ErreurService } from './api';

const ADRESSE = 'https://api.open-meteo.com/v1/forecast?latitude=35.57&longitude=-5.37&timezone=Africa%2FCasablanca'
  + '&current=temperature_2m,relative_humidity_2m,shortwave_radiation,diffuse_radiation';

export async function meteoActuelle() {
  const controle = new AbortController();
  const minuteur = setTimeout(() => controle.abort(), 8000);
  try {
    const r = await fetch(ADRESSE, { signal: controle.signal });
    if (!r.ok) throw new Error(r.status);
    const { current: c } = await r.json();
    return {
      jour: c.time.slice(0, 10),
      heure: Number(c.time.slice(11, 13)),
      meteo: { temperature: c.temperature_2m, humidite: c.relative_humidity_2m, rayonnement: c.shortwave_radiation, rayonnement_diffus: c.diffuse_radiation },
    };
  } catch {
    throw new ErreurService('Météo actuelle indisponible. Vérifiez la connexion à internet.');
  } finally {
    clearTimeout(minuteur);
  }
}
