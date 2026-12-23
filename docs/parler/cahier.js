// Le cahier commun : Firebase, le même projet que les applications familiales.
//   shadow_chat/<salon>/messages/<id>   shadow_chat/<salon>/etat/shadow   shadow_chat/<salon>/avatar/<n>
import { firebaseConfig } from './firebase-config.js';

const DERNIERS = 120;
let base = null;

async function connecter() {
  if (base) return base;
  const fb = await import('./vendor/firebase.js');
  const app = fb.initializeApp(firebaseConfig);
  const auth = fb.initializeAuth(app, { persistence: [fb.indexedDBLocalPersistence, fb.browserLocalPersistence] });
  const db = fb.initializeFirestore(app, { localCache: fb.persistentLocalCache({ tabManager: fb.persistentMultipleTabManager() }) });
  if (location.hostname === 'localhost' && new URLSearchParams(location.search).has('emulateur')) {
    fb.connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true });
    fb.connectFirestoreEmulator(db, '127.0.0.1', 8080);
  }
  await auth.authStateReady();
  if (!auth.currentUser) await fb.signInAnonymously(auth);
  return base = { fb, db };
}

/** « ouvert », ou « inconnu » si aucun Shadow n'a jamais ouvert ce salon. */
export async function verifier(salon) {
  const { fb, db } = await connecter();
  return (await fb.getDocFromServer(fb.doc(db, 'shadow_chat', salon, 'etat', 'shadow'))).exists() ? 'ouvert' : 'inconnu';
}

export async function ouvrir(salon, { surMessages, surEtat, surErreur }) {
  const { fb, db } = await connecter();
  const messages = fb.collection(db, 'shadow_chat', salon, 'messages');
  const heure = d => d.get('horodatage', { serverTimestamps: 'estimate' })?.toMillis() ?? Date.now();

  fb.onSnapshot(fb.query(messages, fb.orderBy('horodatage'), fb.limitToLast(DERNIERS)), { includeMetadataChanges: true },
    s => surMessages(s.docs.map(d => ({ id: d.id, ...d.data(), t: heure(d), enRoute: d.metadata.hasPendingWrites })), s.metadata.fromCache),
    surErreur);
  fb.onSnapshot(fb.doc(db, 'shadow_chat', salon, 'etat', 'shadow'),
    d => d.exists() && surEtat({ ...d.data(), maj: d.data().maj?.toMillis() ?? 0 }), surErreur);

  return {
    envoyer: (id, { texte, genre, vocal }) => fb.setDoc(fb.doc(messages, id),
      { expediteur: 'anthony', texte, genre, vocal, statut: 'envoye', horodatage: fb.serverTimestamp() }).catch(surErreur),

    /** L'image envoyée par le pont, recollée ; null si elle est incomplète. */
    async avatar(signature) {
      const attendus = Number(signature.split('-')[1]);
      const s = await fb.getDocs(fb.collection(db, 'shadow_chat', salon, 'avatar'));
      const bons = s.docs.filter(d => d.get('signature') === signature).sort((a, b) => a.id - b.id);
      if (bons.length !== attendus) return null;
      return new Blob(bons.map(d => d.get('donnees').toUint8Array()), { type: bons[0].get('genre') });
    }
  };
}
