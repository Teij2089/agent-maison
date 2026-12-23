// Démonstration (?demo) : la même application, avec un Shadow de théâtre. Rien ne quitte le téléphone.
const REPONSES = [
  'Salut Anthony. Ici tout est calme. Tu voulais parler de quelque chose en particulier ?',
  'Honnêtement, je commencerais par le plus simple, et je verrais ensuite. Mais c’est toi qui décides.',
  'Je ne sais pas. Je préfère te le dire que d’inventer.',
  'Bonne idée. Le seul point qui me gêne, c’est le temps que ça va te prendre.'
];
const TRAVAIL = /\b(cherche|résume|rédige|écris|ajoute|liste|retiens|compare|prépare)/i;
const attendre = ms => new Promise(r => setTimeout(r, ms));

export async function verifier() { return 'ouvert'; }

export async function ouvrir(_salon, { surMessages, surEtat }) {
  const fil = [], vite = new URLSearchParams(location.search).get('demo') === 'vite' ? 0.1 : 1;
  let n = 0, pause = false, suite = Promise.resolve();
  const publier = () => surMessages(fil.map(m => ({ ...m })), false);
  const etat = (e, detail = '') => surEtat({ etat: pause ? 'pause' : e, detail, maj: Date.now(), validations: 0, avatar: '' });
  const repondre = (a, texte, genre) => { fil.push({ id: `${a.id}-r${fil.length}`, expediteur: 'shadow', texte, genre, statut: 'publie', reponse_a: a.id, t: Date.now() }); };
  async function traiter(m) {
    await attendre(500 * vite); m.statut = 'recu'; publier();
    while (pause) await attendre(200);
    etat('reflexion', 'je réfléchis'); await attendre(2600 * vite);
    if (m.genre === 'tache' || TRAVAIL.test(m.texte)) {
      if (m.genre !== 'tache') { repondre(m, 'Ça, c’est un vrai travail : je m’y mets. Je te réponds ici dès que j’ai fini.', 'accuse'); publier(); }
      for (const d of ['je prépare mes étapes', 'j’utilise l’outil chercher_web', 'je vérifie mon résultat']) { etat('travail', d); await attendre(2600 * vite); }
      repondre(m, 'C’est fait. Voilà ce que j’en retiens :\n\n- **Le plus sûr** : garder ce qui marche déjà.\n- **Le plus rapide** : n’en changer qu’une partie.\n\nMes doutes :\n- Ceci est une démonstration, je n’ai rien cherché du tout.', 'tache');
    } else repondre(m, REPONSES[n++ % REPONSES.length], 'discussion');
    m.statut = 'repondu'; publier(); etat('repos');
  }
  setTimeout(() => { publier(); etat('repos'); });
  setInterval(() => pause && etat('pause'), 60000);
  return {
    envoyer(id, m) {
      const message = { id, expediteur: 'anthony', statut: 'envoye', t: Date.now(), ...m };
      fil.push(message); publier();
      if (m.genre === 'pause' || m.genre === 'reprise') { pause = m.genre === 'pause'; message.statut = 'repondu'; publier(); etat('repos'); }
      else suite = suite.then(() => traiter(message));
    },
    avatar: async () => null
  };
}
