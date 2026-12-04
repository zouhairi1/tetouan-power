import { useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Bande } from '../components/Bande';
import { Bouton } from '../components/Bouton';
import { useJournee } from '../hooks/useJournee';
import { jourRejoue, prevoirInstant } from '../services/api';
import { meteoActuelle } from '../services/meteo';
import { couleurs, nombre, polices } from '../theme';

const REGLAGES = [
  { nom: 'temperature', titre: 'Température', unite: '°C', min: 0, max: 45, pas: 1 },
  { nom: 'humidite', titre: 'Humidité', unite: '%', min: 0, max: 100, pas: 5 },
  { nom: 'vent', titre: 'Vent', unite: 'm/s', min: 0, max: 20, pas: 1 },
];
const DEFAUT = { temperature: 25, humidite: 65, vent: 3, rayonnement: 0, rayonnement_diffus: 0 };

function Reglage({ titre, valeur, moins, plus }) {
  return (
    <View style={s.reglage}>
      <View style={s.libelle}>
        <Text style={s.titre}>{titre}</Text>
        <Text style={s.valeur}>{valeur}</Text>
      </View>
      {[['−', moins, 'Diminuer'], ['+', plus, 'Augmenter']].map(([signe, action, verbe]) => (
        <Pressable key={signe} onPress={action} accessibilityRole="button" accessibilityLabel={`${verbe} : ${titre}`}
          style={({ pressed }) => [s.touche, pressed && { backgroundColor: couleurs.filet }]}>
          <Text style={s.signe}>{signe}</Text>
        </Pressable>
      ))}
    </View>
  );
}

export default function Prevoir() {
  const { journee } = useJournee();
  const [heure, setHeure] = useState(20);
  const [modifs, setModifs] = useState({}); // seulement ce que le technicien a change
  const [aujourdhui, setAujourdhui] = useState(null); // date du jour si la meteo actuelle est utilisee
  const [meteoEnCours, setMeteoEnCours] = useState(false);
  const [etat, setEtat] = useState({ enCours: false, resultat: null, erreur: null });

  const duJour = journee?.points[heure * 6] ?? DEFAUT; // meteo de la journee a cette heure
  const meteo = { ...duJour, ...modifs };
  const oublier = () => setEtat({ enCours: false, resultat: null, erreur: null });
  const changerHeure = (d) => { setHeure((heure + d + 24) % 24); setModifs({}); setAujourdhui(null); oublier(); };
  const changer = (r, d) => {
    setModifs({ ...modifs, [r.nom]: Math.max(r.min, Math.min(r.max, Math.round(meteo[r.nom]) + d * r.pas)) });
    oublier();
  };

  async function utiliserMeteoActuelle() {
    setMeteoEnCours(true);
    try {
      const m = await meteoActuelle();
      setHeure(m.heure);
      setModifs(m.meteo);
      setAujourdhui(m.jour);
      oublier();
    } catch (e) {
      setEtat({ enCours: false, resultat: null, erreur: e.message });
    }
    setMeteoEnCours(false);
  }

  async function calculer() {
    setEtat({ enCours: true, resultat: null, erreur: null });
    try {
      const jour = aujourdhui ?? journee?.jour ?? jourRejoue();
      const resultat = await prevoirInstant(jour, `${String(heure).padStart(2, '0')}:00`, meteo);
      setEtat({ enCours: false, resultat, erreur: null });
    } catch (e) {
      setEtat({ enCours: false, resultat: null, erreur: e.message });
    }
  }

  const { resultat, erreur, enCours } = etat;
  let detail = 'Réglez l’heure et la météo, puis lancez le calcul.';
  if (aujourdhui) detail = 'Météo actuelle de Tétouan. Lancez le calcul.';
  if (erreur) detail = erreur;
  if (resultat) detail = aujourdhui ? `Estimation pour aujourd'hui à ${heure} h. Modèle entraîné sur 2017.` : `Prévus à ${heure} h. Référence ${resultat.id_requete}.`;

  return (
    <ScrollView style={s.ecran}>
      <View accessibilityLiveRegion="polite">
        <Bande titre={resultat ? `${nombre(resultat.consommation_kw)} kW` : erreur ? 'Pas de prévision' : `Et à ${heure} h ?`}
          detail={detail} />
      </View>
      <View style={s.corps}>
        <Reglage titre="Heure" valeur={`${heure} h`} moins={() => changerHeure(-1)} plus={() => changerHeure(1)} />
        {REGLAGES.map((r) => (
          <Reglage key={r.nom} titre={r.titre} valeur={`${Math.round(meteo[r.nom])} ${r.unite}`} moins={() => changer(r, -1)} plus={() => changer(r, 1)} />
        ))}
        <View style={s.actions}>
          <Bouton texte="Calculer la prévision" onPress={calculer} enCours={enCours} />
          <Bouton texte="Météo actuelle" onPress={utiliserMeteoActuelle} enCours={meteoEnCours} discret />
          <Text style={s.source} accessibilityRole="link" onPress={() => Linking.openURL('https://open-meteo.com/')}>Météo actuelle : Open-Meteo (sauf le vent)</Text>
        </View>
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: couleurs.chaux },
  corps: { paddingHorizontal: 20, paddingVertical: 8, width: '100%', maxWidth: 640 },
  actions: { marginTop: 24, gap: 12 },
  source: { fontFamily: polices.texte, fontSize: 14, color: couleurs.encreDouce, textDecorationLine: 'underline', paddingVertical: 8 },
  reglage: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 16, borderBottomWidth: 1, borderColor: couleurs.filet },
  libelle: { flex: 1 },
  titre: { fontFamily: polices.texte, fontSize: 15, color: couleurs.encreDouce },
  valeur: { fontFamily: polices.titre, fontSize: 24, color: couleurs.encre },
  touche: { width: 52, height: 52, borderRadius: 8, borderWidth: 1, borderColor: '#9fb2a8', backgroundColor: couleurs.surface, alignItems: 'center', justifyContent: 'center' },
  signe: { fontFamily: polices.texte, fontSize: 26, lineHeight: 30, color: couleurs.encre },
});
