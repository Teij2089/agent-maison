// Parler à Shadow : la page. La voix est dans voix.js, le déroulé d'un appel dans appel.js,
// l'échange avec Firebase dans cahier.js, le dessin dans eclipse.js.
import { Appel } from './appel.js';
import { CODE_MINIMAL, normaliser, salon } from './code.js';
import { Eclipse } from './eclipse.js';
import { blocs } from './texte.js';
import { Dictee, Lecture, dicteePossible, lecturePossible } from './voix.js';

const $ = id => document.getElementById(id);
const reglages = {
  lire: (nom, defaut = '') => localStorage.getItem(`shadow.${nom}`) ?? defaut,
  garder: (nom, valeur) => localStorage.setItem(`shadow.${nom}`, valeur)
};
const parametres = new URLSearchParams(location.search);
const demo = parametres.has('demo');
const cahier = import(demo ? './demo.js' : './cahier.js');
const SILENCE_MAXI = 150_000;  // le pont donne signe de vie chaque minute

let lien = null, messages = null, etatRecu = null, avatar = '', portrait = '';
let vus = new Set(), aJour = false, appel = null, dictee = null, lectureDe = '';
const lecture = new Lecture();

// --- Petits outils ---

function el(nom, classe = '', ...contenu) {
  const e = document.createElement(nom);
  if (classe) e.className = classe;
  e.append(...contenu);
  return e;
}
function icone(nom) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), u = document.createElementNS(s.namespaceURI, 'use');
  u.setAttribute('href', `#i-${nom}`);
  s.append(u);
  s.setAttribute('aria-hidden', 'true');
  return s;
}
function changer(bouton, nomIcone, etiquette) {
  bouton.querySelector('use').setAttribute('href', `#i-${nomIcone}`);
  bouton.setAttribute('aria-label', etiquette);
}
const heure = t => new Date(t).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
const secondes = s => s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')}`;
function jour(t) {
  const minuit = d => new Date(d).setHours(0, 0, 0, 0), ecart = Math.round((minuit(Date.now()) - minuit(t)) / 864e5);
  return ecart === 0 ? 'Aujourd’hui' : ecart === 1 ? 'Hier' : new Date(t).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
}
function nouvelId() {
  return Date.now().toString(36) + '-' + Array.from(crypto.getRandomValues(new Uint8Array(6)), o => o.toString(16).padStart(2, '0')).join('');
}
let bandeauPour;
function prevenir(texte, duree = 9000) {
  clearTimeout(bandeauPour);
  $('bandeau').textContent = texte;
  $('bandeau').hidden = !texte;
  if (texte && duree) bandeauPour = setTimeout(() => prevenir(''), duree);
}
function expliquer(e) {
  console.error(e);
  if (e.code === 'permission-denied') return 'Le salon est encore fermé : les règles Firebase de Shadow ne sont pas publiées.';
  if (e.code === 'resource-exhausted') return 'Le quota gratuit du jour est épuisé. Ça repart demain matin.';
  if (['unavailable', 'auth/network-request-failed'].includes(e.code)) return 'Pas de connexion à Internet. Réessaie dans un instant.';
  return `Quelque chose a échoué (${e.code || e.message}).`;
}

// --- L'état de Shadow ---

function etat() {
  if (!etatRecu) return { nom: 'connexion', phrase: 'Connexion…' };
  if (etatRecu.etat === 'absent' || Date.now() - etatRecu.maj > SILENCE_MAXI)
    return { nom: 'absent', phrase: `Injoignable depuis ${jour(etatRecu.maj) === 'Aujourd’hui' ? '' : jour(etatRecu.maj).toLowerCase() + ', '}${heure(etatRecu.maj)}` };
  const detail = etatRecu.detail ? ` : ${etatRecu.detail}` : '';
  return {
    nom: etatRecu.etat,
    phrase: { repos: 'Au repos', reflexion: 'Réfléchit', travail: `Travaille${detail}`, pause: 'En pause', bloque: `Bloqué${detail}` }[etatRecu.etat] || 'Au repos'
  };
}
/** Le plus ancien message d'Anthony qui attend encore une réponse. */
function enSuspens() {
  return (messages || []).find(m => m.expediteur === 'anthony' && !commande(m) && (m.statut === 'envoye' || m.statut === 'recu') && Date.now() - m.t < 864e5);
}
const commande = m => m.genre === 'pause' || m.genre === 'reprise';

function montrerEtat() {
  const e = etat(), pause = e.nom === 'pause';
  document.body.dataset.etat = e.nom;
  $('etat').textContent = e.phrase;
  $('fiche-etat').textContent = e.phrase + '.' + (etatRecu?.validations > 0
    ? ` ${etatRecu.validations === 1 ? 'Une action attend' : `${etatRecu.validations} actions attendent`} ton accord, sur la page de Shadow chez Aurum.` : '');
  changer($('pause'), pause ? 'reprise' : 'pause', pause ? 'Relancer Shadow' : 'Mettre Shadow en pause');
  $('fiche-pause').textContent = pause ? 'Relancer Shadow' : 'Mettre en pause';
  if (!appel) astres.accueil?.humeur(e.nom);
  if (appel?.phase === 'reflexion') montrerPhase('reflexion');
  montrerAttente();
}

function phraseAttente(m) {
  const e = etat(), depuis = secondes(Math.max(0, Math.round((Date.now() - m.t) / 1000)));
  if (e.nom === 'absent') return 'Shadow est injoignable. Il répondra à son retour.';
  if (e.nom === 'pause') return 'Shadow est en pause. Il lira ton message quand tu le relanceras.';
  if (e.nom === 'travail') return `Shadow travaille… ${depuis}`;
  return m.statut === 'envoye' ? 'Ton message part…' : `Shadow réfléchit… ${depuis}`;
}
function montrerAttente() {
  const m = enSuspens(), ligne = $('attente');
  if (!m) return ligne?.remove();
  const a = ligne || Object.assign(el('div', '', el('i'), el('span')), { id: 'attente' });
  a.setAttribute('aria-live', 'off');
  a.className = etat().nom;
  a.lastChild.textContent = phraseAttente(m);
  if ($('fil').lastChild !== a) garderEnBas(() => $('fil').append(a));
}

// --- Le fil ---

const noeuds = new Map();
let enBas = true;
function garderEnBas(dessiner) {
  dessiner();
  if (enBas) $('fil').scrollTop = $('fil').scrollHeight;
}
$('fil').addEventListener('scroll', () => {
  const f = $('fil');
  enBas = f.scrollHeight - f.scrollTop - f.clientHeight < 90;
  $('descendre').hidden = enBas;
}, { passive: true });
$('descendre').onclick = () => { enBas = true; $('fil').scrollTo({ top: $('fil').scrollHeight, behavior: 'smooth' }); };
new ResizeObserver(() => garderEnBas(() => {})).observe($('fil'));

function mettreEnForme(texte) {
  const enLigne = ligne => ligne.map(({ genre, v }) => {
    if (genre === 'texte') return v;
    if (genre !== 'lien') return el(genre === 'gras' ? 'strong' : 'code', '', v);
    return Object.assign(el('a', '', v), { href: v, target: '_blank', rel: 'noopener noreferrer' });
  });
  return blocs(texte).map(b => {
    if (b.genre === 'titre') return el('p', '', el('strong', '', ...enLigne(b.lignes[0])));
    if (b.genre === 'paragraphe') return el('p', '', ...b.lignes.flatMap((l, i) => i ? [el('br'), ...enLigne(l)] : enLigne(l)));
    const liste = el(b.genre === 'puces' ? 'ul' : 'ol', '', ...b.lignes.map(l => el('li', '', ...enLigne(l))));
    if (b.debut > 1) liste.start = b.debut;
    return liste;
  });
}

function dessiner(m, suite, question) {
  if (commande(m)) return el('p', 'note', m.genre === 'pause' ? 'Tu as mis Shadow en pause.' : 'Tu as relancé Shadow.');
  const moi = m.expediteur === 'anthony', pied = el('div', 'pied');
  const n = el('div', `message${moi ? ' moi' : ''}${suite ? ' suite' : ''}${m.genre === 'accuse' ? ' accuse' : ''}`);
  n.append(moi ? el('div', 'bulle', m.texte) : el('div', 'bulle', ...mettreEnForme(m.texte)), pied);
  if (!moi) {
    const duree = question ? Math.round((m.t - question.t) / 1000) : 0;
    pied.append(heure(m.t) + (duree > 0 && duree < 3600 ? `, en ${secondes(duree)}` : ''));
    if (lecturePossible()) {
      const actif = lectureDe === m.id, b = el('button', '', icone(actif ? 'pause' : 'son'), actif ? 'Arrêter' : 'Écouter');
      b.type = 'button';
      b.onclick = () => lectureDe === m.id ? taire() : lire(m);
      pied.append(b);
    }
  } else if (m.statut === 'erreur') {
    const b = el('button', 'rate', 'Renvoyer');
    b.type = 'button';
    b.onclick = () => envoyer(m.texte, m.genre);
    pied.append('Sans réponse', b);
  } else pied.append(`${heure(m.t)}, ${m.enRoute ? 'en route' : m.statut === 'envoye' ? 'envoyé' : 'reçu'}`);
  return n;
}

function montrerFil() {
  if (!messages) return;
  const parId = new Map(messages.map(m => [m.id, m])), enfants = [];
  let avant = null;
  if (!messages.length) enfants.push(accueil());
  for (const m of messages) {
    if (!avant || jour(avant.t) !== jour(m.t)) enfants.push(garder(`jour-${jour(m.t)}`, '', () => el('p', 'jour', jour(m.t))));
    const suite = avant && avant.expediteur === m.expediteur && !commande(avant) && m.t - avant.t < 120_000;
    const question = parId.get(m.reponse_a);
    const cle = JSON.stringify([m.texte, m.statut, m.enRoute, m.t, suite, lectureDe === m.id, question?.t]);
    enfants.push(garder(m.id, cle, () => dessiner(m, suite, question), !vus.has(m.id)));
    avant = m;
  }
  const attente = $('attente');
  if (attente) enfants.push(attente);
  if (messages.length) { astres.accueil?.arreter(); delete astres.accueil; $('accueil')?.remove(); }
  garderEnBas(() => {
    const fil = $('fil');
    if (enfants.length !== fil.childNodes.length || enfants.some((e, i) => e !== fil.childNodes[i])) fil.replaceChildren(...enfants);
  });
  montrerAttente();
}
/** Ne redessine un message que s'il a changé : ni clignotement, ni sélection perdue. */
function garder(id, cle, creer, neuf = false) {
  const connu = noeuds.get(id);
  if (connu?.cle === cle) return connu.noeud;
  const noeud = creer();
  if (neuf && !connu) noeud.classList.add('neuf');
  noeuds.set(id, { cle, noeud });
  return noeud;
}

function accueil() {
  if ($('accueil')) return $('accueil');
  const c = el('canvas');
  const a = Object.assign(el('section', '', el('div', 'astre', c), el('h2', '', 'Je t’écoute, Anthony.'),
    el('p', '', 'Écris-moi, dicte, ou appelle-moi : le téléphone est en haut à droite.')), { id: 'accueil' });
  c.setAttribute('aria-hidden', 'true');
  astres.accueil = new Eclipse(c);
  requestAnimationFrame(() => { poserPortrait(); astres.accueil?.humeur(etat().nom); astres.accueil?.demarrer(); });
  return a;
}

// --- Envoyer et recevoir ---

function envoyer(texte, genre = 'auto', vocal = false) {
  texte = texte.trim().slice(0, 6000);
  if (!texte || !lien) return;
  enBas = true;
  lien.envoyer(nouvelId(), { texte, genre, vocal });
}

function recevoir(liste, deLaCopie) {
  messages = liste;
  const nouveaux = liste.filter(m => !vus.has(m.id));
  montrerFil();
  for (const m of nouveaux) vus.add(m.id);
  // Tant que Firebase n'a pas répondu une première fois, c'est l'historique qui arrive : on ne le lit pas.
  if (!aJour) { aJour = !deLaCopie; return; }
  for (const m of nouveaux) {
    if (m.expediteur !== 'shadow' || Date.now() - m.t > 300_000) continue;
    if (appel) appel.recevoir(m.texte);
    else if (reglages.lire('lecture') === 'oui' && !document.hidden && !dictee) lire(m, true);
  }
}

let suiteLecture = Promise.resolve();
function lire(m, alaSuite = false) {
  if (!alaSuite) taire();
  const tour = lecture.tourDePage = alaSuite ? lecture.tourDePage || {} : {};
  suiteLecture = (alaSuite ? suiteLecture : Promise.resolve()).then(async () => {
    if (lecture.tourDePage !== tour) return;
    lectureDe = m.id; montrerFil();
    await lecture.dire(m.texte);
    if (lectureDe === m.id) { lectureDe = ''; montrerFil(); }
  });
}
function taire() { lecture.tourDePage = null; lecture.couper(); if (lectureDe) { lectureDe = ''; montrerFil(); } }

// --- La saisie ---

const zone = $('texte');
function ajuster() {
  if (!CSS.supports('field-sizing', 'content')) { zone.style.height = 'auto'; zone.style.height = `${zone.scrollHeight}px`; }
  $('envoyer').disabled = !zone.value.trim();
}
zone.addEventListener('input', ajuster);
zone.addEventListener('keydown', e => {
  // Au clavier d'un ordinateur, Entrée envoie ; sur un téléphone, elle va à la ligne.
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && matchMedia('(pointer: fine)').matches) { e.preventDefault(); $('saisie').requestSubmit(); }
});
$('saisie').onsubmit = e => {
  e.preventDefault();
  if (!zone.value.trim()) return;
  dictee?.annuler(); finDictee();
  envoyer(zone.value, $('tache').getAttribute('aria-pressed') === 'true' ? 'tache' : 'auto');
  zone.value = '';
  $('tache').setAttribute('aria-pressed', 'false');
  ajuster();
};
$('tache').onclick = () => $('tache').setAttribute('aria-pressed', String($('tache').getAttribute('aria-pressed') !== 'true'));

function finDictee() {
  dictee = null;
  $('dicter').classList.remove('actif');
  $('dicter').setAttribute('aria-label', 'Dicter');
  zone.placeholder = 'Écris à Shadow';
}
$('dicter').onclick = () => {
  if (dictee) return dictee.finir();
  taire();
  const avant = zone.value.trimEnd(), poser = t => { zone.value = avant && t ? `${avant} ${t}` : avant || t; ajuster(); zone.scrollTop = zone.scrollHeight; };
  dictee = new Dictee({
    surTexte: poser,
    surFin: ({ texte, erreur }) => { finDictee(); poser(texte); if (erreur) prevenir(erreur); }
  }).ouvrir();
  $('dicter').classList.add('actif');
  $('dicter').setAttribute('aria-label', 'Terminer la dictée');
  zone.placeholder = 'Je t’écoute…';
};

function montrerLecture() {
  const oui = reglages.lire('lecture') === 'oui';
  $('lecture').setAttribute('aria-pressed', oui);
  $('lecture').querySelector('use').setAttribute('href', oui ? '#i-son' : '#i-muet');
}
$('lecture').onclick = () => {
  const oui = reglages.lire('lecture') !== 'oui';
  reglages.garder('lecture', oui ? 'oui' : 'non');
  if (oui) lecture.debloquer(); else taire();
  montrerLecture();
};

function basculerPause() {
  const pause = etat().nom === 'pause';
  if (etat().nom === 'absent') prevenir('Shadow est injoignable : il recevra la demande à son retour.');
  envoyer(pause ? 'Reprise' : 'Pause', pause ? 'reprise' : 'pause');
}
$('pause').onclick = basculerPause;
$('fiche-pause').onclick = () => { basculerPause(); $('fiche').close(); };

// --- La fiche ---

$('fiche-ouvrir').onclick = () => {
  const voix = lecture.voixFrancaises();
  $('reglages-voix').hidden = !voix.length;
  $('voix').replaceChildren(...voix.map(v => Object.assign(el('option', '', v.name.replace(/^(Google|Microsoft) /, '')), { value: v.voiceURI, selected: v.voiceURI === lecture.voix })));
  $('vitesse').value = lecture.vitesse;
  $('fiche').showModal();
};
$('voix').onchange = e => reglages.garder('voix', lecture.voix = e.target.value);
$('vitesse').onchange = e => { lecture.vitesse = Number(e.target.value); reglages.garder('vitesse', lecture.vitesse); };
$('essai').onclick = () => { taire(); lecture.dire('Salut Anthony. C’est Shadow. Voilà à quoi je ressemble, en paroles.'); };
$('fiche-fermer').onclick = () => $('fiche').close();
$('fiche').onclick = e => e.target === $('fiche') && $('fiche').close();
$('fiche').onclose = () => !lectureDe && lecture.couper();
$('oublier').onclick = async () => {
  if (!confirm('Ce téléphone devra redemander le code. La discussion, elle, est conservée. Continuer ?')) return;
  localStorage.clear();
  for (const b of await indexedDB.databases?.() || []) indexedDB.deleteDatabase(b.name);
  await caches.delete('shadow-avatar');
  location.reload();
};

// --- L'appel ---

const astres = {};
let debutAppel = 0, chrono = 0, veille = null;

function transition(faire) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return void faire();
  document.startViewTransition(faire);
}

$('appeler').onclick = () => {
  if (!lien) return;
  if (!dicteePossible()) return prevenir('Ce navigateur ne sait pas écouter. L’appel marche avec Chrome sur Android.');
  taire(); dictee?.annuler(); finDictee();
  lecture.debloquer();
  transition(() => {
    $('petit-astre').style.viewTransitionName = 'none';
    $('appel').showModal();
    poserPortrait();
    (astres.appel ??= new Eclipse($('eclipse-appel'))).demarrer();
    astres.appel.portrait(!!portrait);
    demarrerAppel();
  });
  history.pushState({ appel: true }, '');  // le bouton « retour » du téléphone raccroche
};

function demarrerAppel() {
  debutAppel = Date.now();
  clearInterval(chrono);
  chrono = setInterval(minuter, 1000);
  minuter();
  lecture.surSyllabe = () => astres.appel?.syllabe();
  appel = new Appel({
    ouvrirDictee: retours => { navigator.vibrate?.(12); return new Dictee(retours).ouvrir(); },
    lecture: { dire: t => { sousTitre(t, true); return lecture.dire(t); }, couper: () => lecture.couper() },
    envoyer: t => envoyer(t, 'auto', true),
    surPhase: montrerPhase,
    surTexte: t => { sousTitre(t); changer($('parler'), t ? 'envoyer' : 'micro', 'Envoyer maintenant'); astres.appel?.syllabe(); }
  });
  appel.demarrer();
  garderEcranAllume();
}

function minuter() {
  const s = Math.floor((Date.now() - debutAppel) / 1000);
  $('duree').textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
function sousTitre(texte, shadow = false) {
  $('sous-titre').replaceChildren(el('span', '', texte));
  $('sous-titre').classList.toggle('shadow', shadow);
}

function montrerPhase(phase, message = '') {
  if (phase === 'fini') return;
  const e = etat(), suspens = enSuspens(), attente = suspens && ['absent', 'pause'].includes(e.nom);
  $('appel').dataset.phase = phase;
  $('phase').textContent = {
    ecoute: 'Je t’écoute',
    reflexion: attente ? { absent: 'Injoignable', pause: 'En pause' }[e.nom] : e.nom === 'travail' ? 'Je travaille' : 'Je réfléchis',
    parole: '',
    veille: message ? 'Micro fermé' : suspens ? 'Je m’en occupe' : 'Je suis là'
  }[phase];
  if (phase === 'ecoute') sousTitre('');
  if (phase === 'reflexion' && attente) sousTitre(phraseAttente(suspens));
  if (phase === 'veille') sousTitre(message || 'Touche le micro quand tu veux parler.');
  changer($('parler'), 'micro', { ecoute: 'Envoyer maintenant', parole: 'Couper la parole à Shadow', reflexion: 'Ajouter quelque chose', veille: 'Parler' }[phase]);
  astres.appel?.humeur(phase === 'reflexion' ? (attente || e.nom === 'travail' ? e.nom : 'reflexion') : phase === 'veille' ? (suspens ? 'travail' : 'repos') : phase);
}
$('parler').onclick = () => appel?.toucher();

function raccrocher() {
  if (!appel) return;
  appel.raccrocher();
  appel = null;
  clearInterval(chrono);
  veille?.release().catch(() => {});
  veille = null;
  transition(() => {
    astres.appel?.arreter();
    $('appel').close();
    $('petit-astre').style.viewTransitionName = '';
  });
  if (history.state?.appel) history.back();
  montrerEtat();
}
$('raccrocher').onclick = raccrocher;
$('appel').addEventListener('cancel', e => { e.preventDefault(); raccrocher(); });
addEventListener('popstate', raccrocher);

async function garderEcranAllume() { try { veille = await navigator.wakeLock?.request('screen'); if (!appel) veille?.release(); } catch { /* batterie faible : tant pis */ } }
document.addEventListener('visibilitychange', () => {
  if (document.hidden) appel?.suspendre();
  else { if (appel) garderEcranAllume(); if (lien) montrerEtat(); }
});

// --- Le vrai visage de Shadow, s'il arrive par le salon ---

async function chargerAvatar(signature) {
  if (signature === avatar) return;
  avatar = signature;
  if (!signature) { portrait = ''; return poserPortrait(); }
  const boite = await caches.open('shadow-avatar'), adresse = `avatar-${signature}`;
  let image = await (await boite.match(adresse))?.blob();
  if (!image) {
    image = await lien.avatar(signature).catch(() => null);
    if (!image) { avatar = ''; return; }  // pas encore complet : on réessaiera au prochain signe de vie
    for (const c of await boite.keys()) await boite.delete(c);
    await boite.put(adresse, new Response(image, { headers: { 'Content-Type': image.type } }));
  }
  if (portrait) URL.revokeObjectURL(portrait);
  portrait = URL.createObjectURL(image);
  poserPortrait();
}
function poserPortrait() {
  for (const cadre of document.querySelectorAll('.petit-astre, .astre')) {
    cadre.querySelector('img')?.remove();
    if (portrait) cadre.append(Object.assign(new Image(), { src: portrait, alt: '' }));
  }
  for (const a of Object.values(astres)) a?.portrait(!!portrait);
}

// --- Ouvrir le salon ---

async function entrer(adresse) {
  $('entree').hidden = true;
  $('discussion').hidden = false;
  astres.entree?.arreter();
  montrerEtat();
  try {
    lien = await (await cahier).ouvrir(adresse, {
      surMessages: recevoir,
      surEtat: e => { etatRecu = e; montrerEtat(); if (lien) chargerAvatar(e.avatar || ''); },
      surErreur: e => prevenir(expliquer(e), 0)
    });
    if (etatRecu?.avatar) chargerAvatar(etatRecu.avatar);
  } catch (e) { prevenir(expliquer(e), 0); }
  if (demo) prevenir('Démonstration : ce Shadow récite, il ne réfléchit pas.', 6000);
  if (parametres.has('appeler') && lien) prevenir('Touche le téléphone, en haut à droite, pour lancer l’appel.');
}

$('code').addEventListener('input', () => { $('erreur-code').textContent = ''; });
$('form-code').onsubmit = async e => {
  e.preventDefault();
  if (normaliser($('code').value).length < CODE_MINIMAL) { $('erreur-code').textContent = 'Ce code est trop court.'; return; }
  $('entrer').disabled = true;
  $('entrer').textContent = 'J’ouvre…';
  astres.entree.humeur('reflexion');
  try {
    const adresse = await salon($('code').value);
    if (await (await cahier).verifier(adresse) === 'inconnu') throw Object.assign(new Error(), { phrase: 'Aucun Shadow ne répond à ce code. Vérifie-le, ou demande à Aurum si le pont tourne.' });
    reglages.garder('salon', adresse);
    $('code').value = '';
    transition(() => entrer(adresse));
  } catch (err) { $('erreur-code').textContent = err.phrase || expliquer(err); astres.entree.humeur('repos'); }
  $('entrer').disabled = false;
  $('entrer').textContent = 'Entrer';
};

lecture.voix = reglages.lire('voix');
lecture.vitesse = Number(reglages.lire('vitesse', '1'));
$('dicter').hidden = !dicteePossible();
$('lecture').hidden = !lecturePossible();
montrerLecture();
setInterval(() => lien && !document.hidden && montrerEtat(), 1000);
if (reglages.lire('salon') || demo) entrer(reglages.lire('salon'));
else {
  $('entree').hidden = false;
  (astres.entree = new Eclipse($('eclipse-entree'))).demarrer();
}
if ('serviceWorker' in navigator && !demo) navigator.serviceWorker.register('sw.js').catch(() => {});
