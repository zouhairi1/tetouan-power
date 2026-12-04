import Constants from 'expo-constants';

// L'API tourne sur le poste qui sert l'application : son adresse est trouvee toute seule,
// dans le navigateur comme sur un telephone du meme wifi.
const hote = Constants.expoConfig?.hostUri?.split(':')[0]
  ?? (typeof window !== 'undefined' && window.location ? window.location.hostname : 'localhost');

export const API = {
  url: process.env.EXPO_PUBLIC_API_URL ?? `http://${hote}:8010`,
  cle: process.env.EXPO_PUBLIC_API_KEY ?? '', // fichier .env.local, jamais commite
};
