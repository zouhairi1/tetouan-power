import { useFonts } from 'expo-font';
import { Tabs } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';
import { FournisseurJournee } from '../hooks/useJournee';
import { couleurs, polices } from '../theme';

SplashScreen.preventAutoHideAsync();

const icone = (d) => function Icone({ color }) {
  return <Svg width={24} height={24} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><Path d={d} /></Svg>;
};
const IconeCourbe = icone('M3 17c3 0 3-5 6-5s3 2 5 2 3-9 7-9');
const IconeReglages = icone('M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5v5M8 14.5v5');

export default function Disposition() {
  const { bottom } = useSafeAreaInsets();
  const [pretes, erreur] = useFonts({
    [polices.titre]: require('../../assets/fonts/RedHatDisplay_700Bold.ttf'),
    [polices.texte]: require('../../assets/fonts/RedHatText_400Regular.ttf'),
    [polices.fort]: require('../../assets/fonts/RedHatText_600SemiBold.ttf'),
  });
  useEffect(() => { if (pretes || erreur) SplashScreen.hideAsync(); }, [pretes, erreur]);
  if (!pretes && !erreur) return null;

  return (
    <FournisseurJournee>
      <StatusBar style="light" />
      <Tabs screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: couleurs.zellige,
        tabBarInactiveTintColor: couleurs.encreDouce,
        tabBarStyle: { backgroundColor: couleurs.surface, borderTopColor: couleurs.filet, height: 64 + bottom, paddingTop: 6 },
        tabBarLabelStyle: { fontFamily: polices.fort, fontSize: 12 },
      }}>
        <Tabs.Screen name="index" options={{ title: "Aujourd'hui", tabBarIcon: IconeCourbe }} />
        <Tabs.Screen name="prevoir" options={{ title: 'Simuler', tabBarIcon: IconeReglages }} />
      </Tabs>
    </FournisseurJournee>
  );
}
