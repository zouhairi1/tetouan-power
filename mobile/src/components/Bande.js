import { StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Polygon } from 'react-native-svg';
import { couleurs, polices } from '../theme';
import { pointsEtoile } from './Etoile';

// Bandeau vert : la reponse a la question de l'ecran
export function Bande({ titre, detail }) {
  const { top } = useSafeAreaInsets();
  return (
    <View style={[s.bande, { paddingTop: top + 18 }]}>
      <View style={s.marque}>
        <Svg width={20} height={20}><Polygon points={pointsEtoile(10, 10, 10)} fill={couleurs.safran} /></Svg>
        <Text style={s.nom}>Tétouan Power</Text>
      </View>
      <Text style={s.titre} accessibilityRole="header">{titre}</Text>
      <Text style={s.detail}>{detail}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  bande: { backgroundColor: couleurs.profond, paddingHorizontal: 20, paddingBottom: 26 },
  marque: { flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 26 },
  nom: { color: '#fff', fontFamily: polices.titre, fontSize: 16 },
  titre: { color: '#fff', fontFamily: polices.titre, fontSize: 38, lineHeight: 42, letterSpacing: -0.8 },
  detail: { color: couleurs.surVert, fontFamily: polices.texte, fontSize: 16, lineHeight: 23, marginTop: 8 },
});
