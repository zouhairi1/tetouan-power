import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useJournee } from '../hooks/useJournee';
import { couleurs, polices } from '../theme';

export const ZONES = { ville: 'Ville', zone1: 'Zone 1', zone2: 'Zone 2', zone3: 'Zone 3' };

export function Zones() {
  const { zone, setZone } = useJournee();
  return (
    <View style={s.zones} accessibilityRole="radiogroup" accessibilityLabel="Zone">
      {Object.entries(ZONES).map(([code, nom]) => (
        <Pressable key={code} onPress={() => setZone(code)} accessibilityRole="radio" accessibilityState={{ checked: code === zone }}
          aria-checked={code === zone} style={[s.zone, code === zone && s.choisie]}>
          <Text style={[s.nom, code === zone && { color: '#fff' }]}>{nom}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  zones: { flexDirection: 'row', borderWidth: 1, borderColor: '#9fb2a8', borderRadius: 8, overflow: 'hidden', backgroundColor: couleurs.surface },
  zone: { flex: 1, minHeight: 48, alignItems: 'center', justifyContent: 'center' },
  choisie: { backgroundColor: couleurs.encre },
  nom: { fontFamily: polices.fort, fontSize: 15, color: couleurs.encre },
});
