import AsyncStorage from '@react-native-async-storage/async-storage';
import { createContext, createElement, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { prevoirJournee } from '../services/api';

const CLE = 'journee-v2-'; // une sauvegarde par zone
const Contexte = createContext(null);

// Charge la journee une fois pour toute l'application, et garde la derniere pour le hors connexion.
export function FournisseurJournee({ children }) {
  const [zone, setZone] = useState('ville');
  const [etat, setEtat] = useState({ chargement: true, journee: null, erreur: null, recueA: null });
  const demande = useRef(0);

  const charger = useCallback(async () => {
    const numero = ++demande.current;
    const afficher = (e) => { if (numero === demande.current) setEtat({ chargement: false, ...e }); }; // une reponse en retard est ignoree
    setEtat((e) => ({ ...e, chargement: true }));
    try {
      const journee = await prevoirJournee(zone);
      const recueA = new Date().toISOString();
      afficher({ journee, erreur: null, recueA });
      await AsyncStorage.setItem(CLE + zone, JSON.stringify({ journee, recueA }));
    } catch (e) {
      const garde = JSON.parse((await AsyncStorage.getItem(CLE + zone)) ?? 'null');
      afficher({ erreur: e.message, journee: garde?.journee ?? null, recueA: garde?.recueA ?? null });
    }
  }, [zone]);

  useEffect(() => {
    charger();
    const t = setInterval(charger, 600000); // nouvelles mesures toutes les 10 minutes
    return () => clearInterval(t);
  }, [charger]);
  return createElement(Contexte.Provider, { value: { ...etat, zone, setZone, charger } }, children);
}

export const useJournee = () => useContext(Contexte);
