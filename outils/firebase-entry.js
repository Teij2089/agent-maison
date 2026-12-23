// Le strict nécessaire de Firebase pour « Parler à Shadow ». Pour refaire docs/parler/vendor/firebase.js :
//   npm install firebase esbuild   (dans un dossier à part)
//   npx esbuild firebase-entry.js --bundle --minify --format=esm --outfile=firebase.js
export { initializeApp } from 'firebase/app';
export { initializeAuth, indexedDBLocalPersistence, browserLocalPersistence, signInAnonymously, connectAuthEmulator } from 'firebase/auth';
export {
  initializeFirestore, persistentLocalCache, persistentMultipleTabManager, connectFirestoreEmulator,
  collection, doc, query, orderBy, limitToLast, onSnapshot, setDoc, getDocFromServer, getDocs, serverTimestamp
} from 'firebase/firestore';
