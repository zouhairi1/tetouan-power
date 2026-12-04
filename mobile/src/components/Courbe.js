import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import Svg, { Line, Path, Polygon, Rect, Text as TexteSvg } from 'react-native-svg';
import { couleurs, nombre, polices } from '../theme';
import { pointsEtoile } from './Etoile';

const H = 250, M = { h: 12, b: 28, g: 34, d: 8 }, PAS = 10000;
const chemin = (pts) => pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('');

// Courbe de la journee : mesures jusqu'a maintenant, prevision pour la suite. Glisser le doigt pour lire une heure.
export function Courbe({ points, maintenant, pic }) {
  const [largeur, setLargeur] = useState(0);
  const [doigt, setDoigt] = useState(null);
  const n = points.length, l = largeur - M.g - M.d, h = H - M.h - M.b;
  const valeurs = points.flatMap((p, i) => (i <= maintenant ? [p.prevision_kw, p.reel_kw] : [p.prevision_kw]));
  const bas = Math.floor(Math.min(...valeurs) / PAS) * PAS, haut = Math.ceil(Math.max(...valeurs) / PAS) * PAS;
  const x = (i) => M.g + (i / (n - 1)) * l, y = (v) => M.h + (1 - (v - bas) / (haut - bas)) * h;
  const lever = points.findIndex((p) => p.rayonnement >= 5);
  const coucher = points.findLastIndex((p) => p.rayonnement >= 5);
  const graduations = Array.from({ length: (haut - bas) / PAS + 1 }, (_, i) => bas + i * PAS);
  const viser = (e) => setDoigt(Math.max(0, Math.min(n - 1, Math.round(((e.nativeEvent.locationX - M.g) / l) * (n - 1)))));
  const lu = points[doigt ?? maintenant], mesure = (doigt ?? maintenant) <= maintenant;

  return (
    <View>
      <Text style={s.heure}>{doigt === null ? `Maintenant, ${lu.heure}` : lu.heure}</Text>
      <View style={s.lecture}>
        <View style={s.valeur}><View style={[s.trait, { backgroundColor: couleurs.zellige }]} /><Text style={s.texte}>Prévu <Text style={s.fort}>{nombre(lu.prevision_kw)} kW</Text></Text></View>
        <View style={s.valeur}><View style={[s.trait, { backgroundColor: couleurs.encre }]} /><Text style={s.texte}>Mesuré <Text style={s.fort}>{mesure ? `${nombre(lu.reel_kw)} kW` : 'à venir'}</Text></Text></View>
      </View>
      <View style={{ height: H, userSelect: 'none' }} onLayout={(e) => setLargeur(e.nativeEvent.layout.width)}
        onStartShouldSetResponder={() => true} onMoveShouldSetResponder={() => true} onResponderTerminationRequest={() => false}
        onResponderGrant={viser} onResponderMove={viser} onResponderRelease={() => setDoigt(null)} onResponderTerminate={() => setDoigt(null)}
        accessibilityLabel={`Courbe de la journée. Pic prévu à ${points[pic].heure}.`}>
        {largeur > 0 && (
          <Svg width={largeur} height={H} style={{ pointerEvents: 'none' }}>
            <Rect x={x(0)} y={M.h} width={x(lever) - x(0)} height={h} fill={couleurs.nuit} />
            <Rect x={x(coucher)} y={M.h} width={x(n - 1) - x(coucher)} height={h} fill={couleurs.nuit} />
            {graduations.map((v) => <Line key={v} x1={M.g} x2={largeur - M.d} y1={y(v)} y2={y(v)} stroke={couleurs.filet} />)}
            {graduations.map((v) => <TexteSvg key={`t${v}`} x={0} y={y(v) + 4} fontSize={12} fontFamily={polices.texte} fill={couleurs.encreDouce}>{`${v / 1000} k`}</TexteSvg>)}
            {[0, 6, 12, 18, 24].map((t) => <TexteSvg key={t} x={M.g + (t / 24) * l} y={H - 6} fontSize={12} fontFamily={polices.texte} fill={couleurs.encreDouce} textAnchor={t === 0 ? 'start' : t === 24 ? 'end' : 'middle'}>{`${t} h`}</TexteSvg>)}
            <Path d={chemin(points.slice(0, maintenant + 1).map((p, i) => [x(i), y(p.reel_kw)]))} stroke={couleurs.encre} strokeWidth={2} fill="none" strokeLinejoin="round" />
            <Path d={chemin(points.map((p, i) => [x(i), y(p.prevision_kw)]))} stroke={couleurs.zellige} strokeWidth={2.5} fill="none" strokeLinejoin="round" />
            <Line x1={x(doigt ?? maintenant)} x2={x(doigt ?? maintenant)} y1={M.h} y2={H - M.b} stroke={couleurs.encre} />
            <Polygon points={pointsEtoile(x(pic), y(points[pic].prevision_kw), 11)} fill={couleurs.safran} stroke={couleurs.chaux} strokeWidth={2} />
          </Svg>
        )}
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  heure: { fontFamily: polices.fort, fontSize: 17, color: couleurs.encre },
  lecture: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 20, marginTop: 4, marginBottom: 12 },
  valeur: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  trait: { width: 14, height: 3, borderRadius: 2 },
  texte: { fontFamily: polices.texte, fontSize: 15, lineHeight: 22, color: couleurs.encreDouce },
  fort: { fontFamily: polices.fort, color: couleurs.encre },
});
