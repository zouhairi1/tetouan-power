import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { Bande } from '../components/Bande';
import { Bouton } from '../components/Bouton';
import { Zones } from '../components/Zones';
import { useJournee } from '../hooks/useJournee';
import { prevoirScenario } from '../services/api';
import { couleurs, heureFr, nombre, polices } from '../theme';

const signe = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + nombre(Math.abs(n));
const picDe = (points) => points.reduce((a, p) => (p.prevision_kw > a.prevision_kw ? p : a));
const VIDE = { enCours: false, pic: null, erreur: null };

export default function Prevoir() {
  const { journee, zone } = useJournee();
  const [hier, setHier] = useState(0); // % ajoute a la consommation de la veille
  const [ferie, setFerie] = useState(false);
  const [etat, setEtat] = useState(VIDE);
  useEffect(() => setEtat(VIDE), [zone, hier, ferie]); // un ancien resultat ne correspond plus aux reglages

  async function calculer() {
    setEtat({ ...VIDE, enCours: true });
    try {
      const r = await prevoirScenario(zone, journee?.jour, hier, ferie);
      setEtat({ ...VIDE, pic: picDe(r.points) });
    } catch (e) {
      setEtat({ ...VIDE, erreur: e.message });
    }
  }

  const { pic, erreur, enCours } = etat;
  const normal = journee?.zone === zone ? picDe(journee.points) : null;
  let detail = 'Changez une hypothèse, puis lancez le calcul.';
  if (erreur) detail = erreur;
  if (pic) detail = `Pic à ${heureFr(pic.heure)}${normal ? `, ${signe(pic.prevision_kw - normal.prevision_kw)} kW par rapport à une journée normale` : ''}.`;

  return (
    <ScrollView style={s.ecran}>
      <View accessibilityLiveRegion="polite">
        <Bande titre={pic ? `${nombre(pic.prevision_kw)} kW` : erreur ? 'Pas de prévision' : 'Et si hier avait été différent ?'} detail={detail} />
      </View>
      <View style={s.corps}>
        <Zones />
        <View style={s.reglage}>
          <View style={s.libelle}>
            <Text style={s.titre}>Consommation de la veille</Text>
            <Text style={s.valeur}>{signe(hier)} %</Text>
          </View>
          {[['−', -5, 'Diminuer'], ['+', 5, 'Augmenter']].map(([texte, pas, verbe]) => (
            <Pressable key={texte} onPress={() => setHier(Math.max(-30, Math.min(30, hier + pas)))} accessibilityRole="button"
              accessibilityLabel={`${verbe} la consommation de la veille`} style={({ pressed }) => [s.touche, pressed && { backgroundColor: couleurs.filet }]}>
              <Text style={s.signe}>{texte}</Text>
            </Pressable>
          ))}
        </View>
        <View style={s.reglage}>
          <Text style={[s.libelle, s.ferie]}>Jour férié</Text>
          <Switch value={ferie} onValueChange={setFerie} accessibilityLabel="Jour férié"
            trackColor={{ true: couleurs.zellige, false: '#9fb2a8' }} thumbColor="#fff" activeThumbColor="#fff" />
        </View>
        <View style={s.actions}><Bouton texte="Calculer la prévision" onPress={calculer} enCours={enCours} /></View>
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: couleurs.chaux },
  corps: { padding: 20, width: '100%', maxWidth: 640 },
  actions: { marginTop: 24 },
  reglage: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 84, paddingVertical: 16, borderBottomWidth: 1, borderColor: couleurs.filet },
  libelle: { flex: 1 },
  titre: { fontFamily: polices.texte, fontSize: 15, color: couleurs.encreDouce },
  ferie: { fontFamily: polices.fort, fontSize: 17, color: couleurs.encre },
  valeur: { fontFamily: polices.titre, fontSize: 24, color: couleurs.encre },
  touche: { width: 52, height: 52, borderRadius: 8, borderWidth: 1, borderColor: '#9fb2a8', backgroundColor: couleurs.surface, alignItems: 'center', justifyContent: 'center' },
  signe: { fontFamily: polices.texte, fontSize: 26, lineHeight: 30, color: couleurs.encre },
});
