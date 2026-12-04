import { ActivityIndicator, Pressable, StyleSheet, Text } from 'react-native';
import { couleurs, polices } from '../theme';

export function Bouton({ texte, onPress, enCours = false, discret = false }) {
  return (
    <Pressable style={({ pressed }) => [s.bouton, discret && s.discret, (pressed || enCours) && (discret ? s.discretAppuye : s.appuye)]} disabled={enCours}
      onPress={onPress} accessibilityRole="button">
      {enCours ? <ActivityIndicator color={discret ? couleurs.zellige : '#fff'} accessibilityLabel="Chargement" /> : <Text style={[s.texte, discret && { color: couleurs.encre }]}>{texte}</Text>}
    </Pressable>
  );
}

const s = StyleSheet.create({
  bouton: { backgroundColor: couleurs.zellige, borderRadius: 8, minHeight: 52, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 24 },
  appuye: { backgroundColor: '#006d4e' },
  discret: { backgroundColor: couleurs.surface, borderWidth: 1, borderColor: '#9fb2a8' },
  discretAppuye: { backgroundColor: couleurs.filet },
  texte: { color: '#fff', fontFamily: polices.fort, fontSize: 17 },
});
