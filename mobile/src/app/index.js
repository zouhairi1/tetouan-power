import { useEffect, useState } from 'react';
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Bande } from '../components/Bande';
import { Bouton } from '../components/Bouton';
import { Courbe } from '../components/Courbe';
import { Zones, ZONES } from '../components/Zones';
import { useJournee } from '../hooks/useJournee';
import { couleurs, heureFr, nombre, polices } from '../theme';

const minutesActuelles = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };

function delai(minutes) {
  const a = Math.abs(minutes);
  const duree = a >= 60 ? `${Math.floor(a / 60)} h ${String(a % 60).padStart(2, '0')}` : `${a} min`;
  return minutes > 0 ? `dans ${duree}` : `il y a ${duree}`;
}

export default function Aujourdhui() {
  const { chargement, journee, erreur, recueA, zone, charger } = useJournee();
  const [minutes, setMinutes] = useState(minutesActuelles);
  useEffect(() => { const t = setInterval(() => setMinutes(minutesActuelles()), 60000); return () => clearInterval(t); }, []);

  if (!journee) {
    return (
      <View style={s.ecran}>
        <Bande titre={chargement ? 'Calcul du prochain pic' : 'Prévision indisponible'} detail={chargement ? 'Un instant.' : erreur} />
        <View style={s.corps}>
          {zone !== 'ville' && <Zones />}
          {chargement ? <ActivityIndicator color={couleurs.zellige} size="large" /> : (
            <>
              <Text style={s.texte}>Aucune prévision n'est encore enregistrée sur ce téléphone. Vérifiez la connexion, puis réessayez.</Text>
              <Bouton texte="Réessayer" onPress={charger} />
            </>
          )}
        </View>
      </View>
    );
  }

  const { points } = journee;
  const kw = points.map((p) => p.actuelle_kw);
  const pic = kw.indexOf(Math.max(...kw));
  const maintenant = Math.floor(minutes / 10);
  const suite = points.filter((p, i) => i > maintenant && i % 6 === 0).slice(0, 5);

  return (
    <ScrollView style={s.ecran} refreshControl={<RefreshControl refreshing={chargement} onRefresh={charger} tintColor={couleurs.zellige} />}>
      <Bande titre={`Pic prévu à ${heureFr(points[pic].heure)}`}
        detail={`${nombre(kw[pic])} kW, ${journee.zone === 'ville' ? 'toute la ville' : ZONES[journee.zone].toLowerCase()}, ${delai(pic * 10 - minutes)}.`} />
      <View style={s.corps}>
        <Zones />
        {erreur && (
          <View style={s.horsLigne} accessibilityRole="alert">
            <Text style={s.fort}>Hors connexion</Text>
            <Text style={s.texte}>Dernière prévision reçue le {new Date(recueA).toLocaleString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}.</Text>
            <Bouton texte="Réessayer" onPress={charger} enCours={chargement} />
          </View>
        )}
        <Courbe points={points} maintenant={maintenant} pic={pic} />
        {suite.length > 0 && (
          <View>
            <Text style={s.titre}>Les prochaines heures</Text>
            {suite.map((p) => (
              <View key={p.heure} style={s.ligne}>
                <Text style={s.fort}>{heureFr(p.heure)}</Text>
                <Text style={s.fort}>{nombre(p.actuelle_kw)} kW</Text>
              </View>
            ))}
          </View>
        )}
        {journee.rejeu && <Text style={s.note}>Démonstration : nous rejouons le {new Date(`${journee.jour}T12:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}.</Text>}
        {journee.secours && <Text style={s.note}>Les mesures d'hier ne sont pas encore arrivées : prévision faite à partir d'avant-hier.</Text>}
      </View>
    </ScrollView>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: couleurs.chaux },
  corps: { padding: 20, gap: 28, width: '100%', maxWidth: 640 },
  texte: { fontFamily: polices.texte, fontSize: 16, lineHeight: 23, color: couleurs.encreDouce },
  fort: { fontFamily: polices.fort, fontSize: 17, color: couleurs.encre },
  titre: { fontFamily: polices.titre, fontSize: 21, color: couleurs.encre, marginBottom: 4 },
  ligne: { flexDirection: 'row', justifyContent: 'space-between', paddingVertical: 14, borderBottomWidth: 1, borderColor: couleurs.filet },
  horsLigne: { gap: 10, padding: 16, backgroundColor: couleurs.surface, borderWidth: 1, borderColor: couleurs.filet, borderRadius: 8 },
  note: { fontFamily: polices.texte, fontSize: 14, color: couleurs.encreDouce },
});
