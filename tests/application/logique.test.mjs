// node --test "tests/application/*.mjs"       (Node 20 ou plus, rien à installer)
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { Appel } from '../../docs/parler/appel.js';
import { salon } from '../../docs/parler/code.js';
import { blocs, phrases, pourLaVoix } from '../../docs/parler/texte.js';
import { assembler } from '../../docs/parler/voix.js';

const RACINE = new URL('../../docs/parler/', import.meta.url);
const tic = (ms = 0) => new Promise(r => setTimeout(r, ms));

test('le code donne le même salon que pont.py', async () => {
  assert.equal(await salon('abcd efgh-2345'), '668fcc2743dc9dd6368cf2a909de000435a1b74b247fdd29323b1caca2000b9e');
});

test('dictée : résultats répétés d’Android et morceaux d’ordinateur', () => {
  const r = (...t) => t.map(transcript => [{ transcript }]);
  assert.equal(assembler(r('bonjour', 'Bonjour Shadow', 'bonjour Shadow ça va', 'bonjour Shadow ça va')), 'bonjour Shadow ça va');
  assert.equal(assembler(r('bonjour Shadow', ' tu vas bien')), 'bonjour Shadow tu vas bien');
  assert.equal(assembler(r('', ' ')), '');
});

test('texte : listes, gras, liens, et jamais de HTML', () => {
  const b = blocs('Voilà :\n- **un** <img src=x>\n- deux\n\n3. trois\n## Fin\nvoir https://ex.fr/a.');
  assert.deepEqual(b.map(x => x.genre), ['paragraphe', 'puces', 'numeros', 'titre', 'paragraphe']);
  assert.deepEqual(b[1].lignes[0], [{ genre: 'gras', v: 'un' }, { genre: 'texte', v: ' <img src=x>' }]);
  assert.equal(b[2].debut, 3);
  assert.deepEqual(b[4].lignes[0].slice(1), [{ genre: 'lien', v: 'https://ex.fr/a' }, { genre: 'texte', v: '.' }]);
  assert.deepEqual(blocs('a **javascript:x** b')[0].lignes[0].map(m => m.genre), ['texte', 'gras', 'texte']);
});

test('voix : ni symboles, ni émojis, ni adresses', () => {
  assert.equal(pourLaVoix('## Titre\n- **oui** 👍🏽 `x`\nhttps://ex.fr/a?b=1'), 'Titre\noui x\nun lien');
});

test('voix : des phrases courtes, sans rien perdre', () => {
  assert.deepEqual(phrases('Oui. Non ! Il fait 3.5 degrés.'), ['Oui. Non ! Il fait 3.5 degrés.']);
  const long = `${'mot '.repeat(120)}fin, ${'autre '.repeat(60)}fin.`;
  const p = phrases(long);
  assert.ok(p.every(x => x.length <= 180));
  assert.equal(p.join(' ').replace(/\s+/g, ' '), long.replace(/\s+/g, ' '));
  assert.deepEqual(phrases('👍'), []);
});

/** Un téléphone de théâtre : on parle avec dire(), la lecture se termine avec finLecture(). */
function theatre() {
  const t = { envoyes: [], lus: [], phases: [], micros: 0, ouverts: 0 };
  const appel = new Appel({
    delai: 1,
    ouvrirDictee: ({ surTexte, surFin }) => {
      t.micros++; t.ouverts++;
      assert.equal(t.ouverts, 1, 'deux micros ouverts en même temps');
      let ouvert = true;
      const fermer = () => { if (ouvert) { ouvert = false; t.ouverts--; } };
      t.murmurer = surTexte;
      t.dire = (texte, erreur = '') => { fermer(); surFin({ texte, erreur }); };
      return { finir: () => t.dire(t.dit || ''), annuler: fermer };
    },
    lecture: { dire: x => { assert.equal(t.ouverts, 0, 'le micro écoute Shadow'); t.lus.push(x); return new Promise(r => { t.finLecture = r; }); }, couper: () => t.finLecture?.() },
    envoyer: x => t.envoyes.push(x),
    surPhase: p => t.phases.push(p)
  });
  return Object.assign(t, { appel });
}

test('appel : un tour complet, puis le micro se rouvre', async () => {
  const t = theatre();
  t.appel.demarrer();
  t.dire('Salut Shadow');
  assert.deepEqual([t.envoyes, t.appel.phase], [['Salut Shadow'], 'reflexion']);
  t.appel.recevoir('Salut Anthony');
  assert.equal(t.appel.phase, 'parole');
  t.finLecture(); await tic();
  assert.deepEqual([t.appel.phase, t.micros], ['ecoute', 2]);
});

test('appel : deux silences ferment le micro, un appui le rouvre', async () => {
  const t = theatre();
  t.appel.demarrer();
  t.dire(''); await tic(5);
  assert.equal(t.appel.phase, 'ecoute');
  t.dire(''); await tic(5);
  assert.deepEqual([t.appel.phase, t.micros], ['veille', 2]);
  t.appel.toucher();
  assert.equal(t.appel.phase, 'ecoute');
});

test('appel : Shadow ne coupe pas la parole à Anthony', async () => {
  const t = theatre();
  t.appel.demarrer();
  t.murmurer('Attends je');
  t.appel.recevoir('J’ai fini la tâche');
  assert.equal(t.appel.phase, 'ecoute');
  t.dire('Attends je réfléchis');
  assert.deepEqual([t.envoyes.length, t.lus], [1, ['J’ai fini la tâche']]);
});

test('appel : si Anthony se tait, le message arrivé est lu tout de suite', () => {
  const t = theatre();
  t.appel.demarrer();
  t.appel.recevoir('J’ai fini');
  assert.deepEqual([t.appel.phase, t.lus, t.ouverts], ['parole', ['J’ai fini'], 0]);
});

test('appel : on peut couper la parole à Shadow', async () => {
  const t = theatre();
  t.appel.demarrer(); t.dire('a');
  t.appel.recevoir('un long discours'); t.appel.recevoir('la suite');
  t.appel.toucher(); await tic();
  assert.deepEqual([t.appel.phase, t.lus, t.ouverts], ['ecoute', ['un long discours'], 1]);
});

test('appel : micro refusé, on le dit et on ne boucle pas', async () => {
  const t = theatre();
  t.appel.demarrer(); t.dire('', 'Le micro est bloqué.'); await tic(5);
  assert.deepEqual([t.appel.phase, t.micros], ['veille', 1]);
});

test('appel : après avoir raccroché, plus rien ne parle ni n’écoute', async () => {
  const t = theatre();
  t.appel.demarrer(); t.dire('a'); t.appel.recevoir('b');
  t.appel.raccrocher(); t.appel.recevoir('c'); await tic(5);
  assert.deepEqual([t.appel.phase, t.lus, t.ouverts], ['fini', ['b'], 0]);
  t.appel.demarrer(); t.dire(''); t.appel.raccrocher(); await tic(5);
  assert.equal(t.ouverts, 0);
});

test('appel : l’écran éteint met en veille', () => {
  const t = theatre();
  t.appel.demarrer(); t.appel.suspendre();
  assert.deepEqual([t.appel.phase, t.ouverts], ['veille', 0]);
});

test('hors ligne : tous les fichiers de l’application sont dans sw.js, et existent', () => {
  const liste = [...readFileSync(new URL('sw.js', RACINE), 'utf8').match(/FICHIERS = \[([^\]]+)\]/)[1].matchAll(/'([^']+)'/g)].map(m => m[1]);
  for (const f of liste.filter(f => f !== './')) readFileSync(new URL(f, RACINE));
  for (const f of readdirSync(RACINE).filter(f => /\.(js|css|html|webmanifest)$/.test(f) && f !== 'sw.js')) assert.ok(liste.includes(f), f);
});
