import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, createElement, useCallback, useContext, useEffect, useState } from 'react';
import { prevoirJournee } from '../services/api';

const CLE = 'derniere-journee';
const Contexte = createContext(null);

// Charge la journee une fois pour toute l'application, et garde la derniere pour le hors connexion.
export function FournisseurJournee({ children }) {
  const [etat, setEtat] = useState({ chargement: true, journee: null, erreur: null, recueA: null });

  const charger = useCallback(async () => {
    setEtat((e) => ({ ...e, chargement: true }));
    try {
      const journee = await prevoirJournee();
      const recueA = new Date().toISOString();
      setEtat({ chargement: false, journee, erreur: null, recueA });
      await AsyncStorage.setItem(CLE, JSON.stringify({ journee, recueA }));
    } catch (e) {
      const garde = JSON.parse((await AsyncStorage.getItem(CLE)) ?? 'null');
      setEtat({ chargement: false, erreur: e.message, journee: garde?.journee ?? null, recueA: garde?.recueA ?? null });
    }
  }, []);

  useEffect(() => { charger(); }, [charger]);
  return createElement(Contexte.Provider, { value: { ...etat, charger } }, children);
}

export const useJournee = () => useContext(Contexte);
