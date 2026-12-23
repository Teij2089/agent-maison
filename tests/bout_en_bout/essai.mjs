// L'essai complet : la vraie application, les vraies règles, le vrai pont.py. Seuls le téléphone (le cerveau),
// le micro et le haut-parleur sont faux. Rien ne touche la vraie base. Mode d'emploi dans docs/parler/README.md.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import http from 'node:http';
import { tmpdir } from 'node:os';
import { extname, join } from 'node:path';
import { chromium, devices } from 'playwright';
import { salon } from '../../docs/parler/code.js';

const RACINE = new URL('../../', import.meta.url).pathname, PROJET = 'liste-courses-867a9';
const CODE = `TEST-${randomBytes(4).toString('hex').toUpperCase()}`;  // un salon neuf à chaque essai
const SALON = await salon(CODE), VUES = process.argv[2];
if (VUES) mkdirSync(VUES, { recursive: true });
const maison = mkdtempSync(join(tmpdir(), 'shadow-'));
const ok = t => console.log('✔', t);
const attendre = ms => new Promise(r => setTimeout(r, ms));
async function jusqua(quoi, f, ms = 15000) {
  for (const fin = Date.now() + ms; Date.now() < fin; await attendre(100)) { const r = await f(); if (r) return r; }
  assert.fail(`Attendu : ${quoi}`);
}
const ecouter = (gestion, port = 0) => new Promise(r => { const s = http.createServer(gestion).listen(port, '127.0.0.1', () => r(s)); });

// --- Le faux téléphone : l'API d'OlliteRT, avec des réponses prévues ---
const recus = [];
let lenteur = 300;
const cerveau = await ecouter(async (q, r) => {
  let corps = '';
  for await (const c of q) corps += c;
  const repondre = o => { r.setHeader('Content-Type', 'application/json'); r.end(JSON.stringify(o)); };
  if (q.url.endsWith('/models')) return repondre({ data: [{ id: 'gemma-de-theatre' }] });
  const { messages } = JSON.parse(corps), dernier = messages.at(-1).content;
  recus.push(messages);
  await attendre(lenteur);
  const texte = messages[0].content.includes('simple discussion')
    ? (/liste/.test(dernier) ? 'TACHE' : `Bien reçu. <b>${dernier}</b>`)
    : /Ne réponds pas encore/.test(dernier) ? '{"bavardage": false, "etapes": ["Ajouter", "Répondre"]}'
      : /correcteur sévère/.test(dernier) ? '{"correct": true, "problemes": [], "doutes": []}'
        : /Résultat de l'outil/.test(dernier) ? 'Le pain est sur la liste.'
          : '{"outil": "ajouter_liste", "arguments": {"liste": "courses", "element": "pain"}}';
  repondre({ choices: [{ message: { content: texte } }] });
});

// --- Les fichiers de l'application ---
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json' };
const site = await ecouter((q, r) => {
  const f = join(RACINE, 'docs', new URL(q.url, 'http://x').pathname.replace(/\/$/, '/index.html'));
  try { const c = readFileSync(f); r.setHeader('Content-Type', TYPES[extname(f)] || 'text/plain'); r.end(c); } catch { r.statusCode = 404; r.end(); }
});
const BASE = `http://localhost:${site.address().port}/parler/`;

// --- Le vrai pont ---
mkdirSync(join(maison, 'donnees'));
writeFileSync(join(maison, 'donnees', 'avatar.png'), readFileSync(join(RACINE, 'docs/parler/icones/icone-512.png')));
let sortiePont = '';
function lancerPont() {
  const p = spawn('python3', ['-u', 'pont.py'], { cwd: RACINE, env: {
    PATH: process.env.PATH, HOME: maison, SHADOW_DOSSIER: join(maison, 'donnees'), SHADOW_CHAT_CODE: CODE,
    PHONE_BRAIN_URL: `http://127.0.0.1:${cerveau.address().port}/v1`, GEMINI_API_KEY: '',
    FIREBASE_AUTH_EMULATOR_HOST: '127.0.0.1:9099', FIRESTORE_EMULATOR_HOST: '127.0.0.1:8080' } });
  for (const f of [p.stdout, p.stderr]) f.on('data', d => { sortiePont += d; });
  return p;
}

// --- Firestore en direct, pour vérifier les règles ---
const jeton = async () => (await (await fetch('http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signUp?key=x',
  { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"returnSecureToken":true}' })).json()).idToken;
const DOCS = `http://127.0.0.1:8080/v1/projects/${PROJET}/databases/(default)/documents`;
const appel = async (chemin, { corps, methode = corps ? 'POST' : 'GET', jeton: j } = {}) =>
  (await fetch(DOCS + chemin, { method: methode, headers: j ? { Authorization: `Bearer ${j}` } : {}, body: corps && JSON.stringify(corps) })).status;

async function essaiDesRegles() {
  const j = await jeton(), s = `shadow_chat/${SALON}`, nom = c => `projects/${PROJET}/databases/(default)/documents/${c}`;
  const v = o => Object.fromEntries(Object.entries(o).map(([k, x]) => [k, { stringValue: x }]));
  const poser = (chemin, champs, heure = 'horodatage') => appel(':commit', { jeton: j, corps: { writes: [{
    update: { name: nom(chemin), fields: v(champs) }, ...(heure && { updateTransforms: [{ fieldPath: heure, setToServerValue: 'REQUEST_TIME' }] }) }] } });
  const message = { expediteur: 'anthony', texte: 'x', statut: 'repondu', genre: 'auto' };  // « repondu » : interdit à la création
  assert.equal(await poser(`${s}/messages/regle-0001`, message), 403);
  assert.equal(await poser(`${s}/messages/regle-0002`, { ...message, statut: 'envoye', admin: 'oui' }), 403);
  assert.equal(await poser(`${s}/messages/regle-0003`, { ...message, statut: 'envoye', horodatage: 'hier' }, ''), 403);
  assert.equal(await poser(`${s}/messages/regle-0004`, { ...message, statut: 'envoye', texte: 'x'.repeat(6001) }), 403);
  assert.equal(await poser(`${s}/messages/..`, { ...message, statut: 'envoye' }) >= 400, true);
  assert.equal(await poser(`shadow_chat/${CODE}/messages/regle-0005`, { ...message, statut: 'envoye' }), 403, 'le code en clair n’est pas un salon');
  assert.equal(await appel(`/${s}/etat/shadow`), 403, 'sans connexion');
  assert.equal(await appel(`/${s}/etat/shadow`, { jeton: j }), 200);
  assert.equal(await appel(`/${s}/etat/shadow`, { jeton: j, methode: 'DELETE' }), 403);
  assert.equal(await appel('/shadow_chat?showMissing=true', { jeton: j }), 403, 'on ne liste pas les salons');
  ok('règles : le salon refuse tout ce qui n’est pas prévu');
  for (const c of ['articles', 'memoire', 'recettes', 'photos', 'inventaire', 'habitudes', 'historique', 'garage', 'bebe', 'budget']) {
    assert.equal(await poser(`familles/ESSAI-42/${c}/a`, { nom: 'x' }, ''), 200, c);
    assert.equal(await appel(`/familles/ESSAI-42/${c}/a`, { jeton: j }), 200, c);
  }
  assert.equal(await poser('familles/ESSAI-42/autre/a', { nom: 'x' }, ''), 403);
  assert.equal(await poser('groupes/ESSAI-42/touge/a', { type: 'col' }, ''), 200);
  assert.equal(await poser('groupes/ESSAI-42/cendre/etat', { a: 'x' }, ''), 200);
  ok('règles : les applications familiales, Touge et Cendrebrume marchent comme avant');
}

const FAUX_VOIX = () => {
  class Micro {
    start() { if (window.__micro) throw new Error('micro déjà ouvert'); window.__micro = this; }
    stop() { if (window.__micro === this) window.__micro = null; setTimeout(() => this.onend?.(), 5); }
    abort() { this.stop(); }
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = Micro;
  window.dire = t => { const m = window.__micro; m.onresult({ results: [[{ transcript: t }]] }); m.stop(); };
  window.__lu = [];
  Object.defineProperty(window, 'speechSynthesis', { value: { speaking: false, cancel() {}, getVoices: () => [{ lang: 'fr-FR', name: 'Voix', voiceURI: 'v' }],
    speak(u) { if (!u.text) return; if (window.__micro) window.__lu.push('MICRO OUVERT PENDANT LA LECTURE'); window.__lu.push(u.text); setTimeout(() => u.onend?.(), 250); } } });
  window.SpeechSynthesisUtterance = class { constructor(t) { this.text = t; } };
};

let pont = null, navigateur = null;
const erreurs = [];
try {
  navigateur = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  // La politique de sécurité de la page n'autorise que Google : on la vérifie d'abord, sans les émulateurs.
  const nue = await navigateur.newPage();
  nue.on('console', m => m.type() === 'error' && erreurs.push(`politique : ${m.text()}`));
  await nue.goto(BASE);
  await nue.waitForSelector('#code');
  await attendre(500);
  await nue.close();
  assert.deepEqual(erreurs, []);
  ok('la page respecte sa propre politique de sécurité');

  const contexte = await navigateur.newContext({ ...devices['Pixel 7'], locale: 'fr-FR', bypassCSP: true });
  await contexte.addInitScript(FAUX_VOIX);
  const p = await contexte.newPage();
  p.setDefaultTimeout(15000);
  p.on('pageerror', e => erreurs.push(e.message));
  const vue = async n => VUES && (await attendre(400), await p.screenshot({ path: join(VUES, `${n}.png`) }));
  const bulles = () => p.locator('.message:not(.moi) .bulle').allTextContents();

  await p.goto(`${BASE}?emulateur`);
  await p.fill('#code', CODE);
  await p.click('#entrer');
  await p.getByText('Aucun Shadow ne répond à ce code').waitFor();
  ok('sans pont, le code est refusé avec une explication');

  pont = lancerPont();
  await jusqua('le pont est ouvert', async () => await appel(`/shadow_chat/${SALON}/etat/shadow`, { jeton: await jeton() }) === 200);
  await p.click('#entrer');
  await p.waitForSelector('#accueil');
  assert.equal(await p.evaluate(c => JSON.stringify(localStorage).includes(c), CODE.slice(5)), false);
  ok('le bon code ouvre le salon, et n’est pas gardé sur le téléphone');
  await jusqua('le vrai avatar', () => p.locator('.petit-astre img').count());
  assert.ok(await p.evaluate(() => { const i = document.querySelector('.petit-astre img'); return i.decode().then(() => i.naturalWidth === 512); }));
  ok('l’avatar de la maison arrive par le salon');
  await vue('1-accueil');

  await essaiDesRegles();

  let debut = Date.now();
  await p.fill('#texte', 'Salut Shadow');
  await p.click('#envoyer');
  await jusqua('« réfléchit »', async () => /Réfléchit/.test(await p.textContent('#etat')));
  await jusqua('la réponse', async () => (await bulles()).length === 1);
  assert.deepEqual(await bulles(), ['Bien reçu. <b>Salut Shadow</b>']);
  assert.equal(recus.length, 1);
  ok(`discussion : un seul passage dans le modèle, ${((Date.now() - debut) / 1000).toFixed(1)} s avec un cerveau de 0,3 s`);

  await p.fill('#texte', 'Ajoute du pain sur la liste');
  await p.click('#envoyer');
  await jusqua('l’accusé', async () => (await bulles()).some(b => /je m'y mets/.test(b)));
  await jusqua('« travaille »', async () => /Travaille/.test(await p.textContent('#etat')));
  await jusqua('le résultat', async () => (await bulles()).includes('Le pain est sur la liste.'));
  assert.match(readFileSync(join(maison, 'donnees/listes/courses.md'), 'utf8'), /- pain/);
  ok('tâche : reconnue, annoncée, faite avec la méthode complète');

  lenteur = 1200;
  await p.click('#tache'); await p.fill('#texte', 'Mets du pain sur la liste'); await p.click('#envoyer');
  await jusqua('« travaille »', async () => /Travaille/.test(await p.textContent('#etat')));
  await p.fill('#texte', 'Tu es toujours là ?'); await p.click('#envoyer');
  await jusqua('l’aparté', async () => (await bulles()).some(b => /toujours là/.test(b)));
  assert.equal((await bulles()).filter(b => b === 'Le pain est sur la liste.').length, 1, 'l’aparté doit arriver avant la fin de la tâche');
  await jusqua('la fin de la tâche', async () => (await bulles()).filter(b => b === 'Le pain est sur la liste.').length === 2);
  lenteur = 300;
  ok('Shadow répond à Anthony pendant une longue tâche');
  await vue('2-discussion');

  await jusqua('au repos', async () => /repos/.test(await p.textContent('#etat')));
  await p.click('#pause');
  await jusqua('en pause', async () => /En pause/.test(await p.textContent('#etat')));
  await p.fill('#texte', 'Message pendant la pause'); await p.click('#envoyer');
  await p.getByText('Shadow est en pause. Il lira ton message').waitFor();
  const avant = (await bulles()).length;
  await attendre(1500);
  assert.equal((await bulles()).length, avant);
  await p.click('#pause');
  await jusqua('la réponse après la pause', async () => (await bulles()).at(-1).includes('Message pendant la pause'));
  ok('pause et reprise depuis le téléphone, sans perdre de message');

  await p.click('#appeler');
  await p.waitForSelector('#appel[data-phase=ecoute]');
  await vue('3-appel');
  for (const t of ['Tu m’entends ?', 'Et maintenant ?']) {
    await jusqua('le micro ouvert', () => p.evaluate(() => !!window.__micro));
    await p.evaluate(x => window.dire(x), t);
    await p.waitForSelector('#appel[data-phase=reflexion]');
    await jusqua('la réponse lue', () => p.evaluate(x => window.__lu.some(l => l.includes(x)), t));
  }
  await jusqua('le micro rouvert', () => p.evaluate(() => !!window.__micro));
  assert.ok(recus.at(-1)[0].content.includes('voix haute'));
  assert.ok(!(await p.evaluate(() => window.__lu)).includes('MICRO OUVERT PENDANT LA LECTURE'));
  await p.goBack();
  await p.waitForSelector('#appel', { state: 'hidden' });
  assert.equal(await p.evaluate(() => !!window.__micro), false);
  ok('appel : deux tours de parole, puis le bouton retour raccroche');

  await p.reload();
  await jusqua('le fil retrouvé', async () => (await bulles()).at(-1)?.includes('Et maintenant'));
  ok('après fermeture, la discussion est retrouvée sans retaper le code');

  pont.kill('SIGINT');
  await jusqua('« injoignable »', async () => /Injoignable/.test(await p.textContent('#etat')));
  await p.fill('#texte', 'Message pendant l’absence'); await p.click('#envoyer');
  await p.getByText('Shadow est injoignable. Il répondra à son retour.').waitFor();
  pont = lancerPont();
  await jusqua('la réponse au retour', async () => (await bulles()).at(-1).includes('pendant l’absence'));
  ok('pont arrêté puis relancé : le message attendait, Shadow y répond');

  assert.equal(readdirSync(join(maison, 'donnees/partage/reception')).length, 0);
  assert.equal(readdirSync(join(maison, 'donnees/partage/envoi')).length, 0);
  assert.deepEqual(erreurs, []);
  console.log('\nTout est bon.');
} catch (e) {
  console.error('\n✘', e.message, '\n--- pont :\n' + sortiePont, erreurs);
  process.exitCode = 1;
} finally {
  pont?.kill('SIGINT');
  await navigateur?.close();
  await attendre(300);
  cerveau.close(); site.close(); cerveau.closeAllConnections(); site.closeAllConnections();
  rmSync(maison, { recursive: true, force: true });
}
