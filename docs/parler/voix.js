// La voix du navigateur : dictée (micro -> texte) et lecture (texte -> haut-parleur), en français.
import { phrases } from './texte.js';

const Reconnaissance = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
export const dicteePossible = () => !!Reconnaissance;
export const lecturePossible = () => 'speechSynthesis' in globalThis;

const ERREURS = {
  'not-allowed': 'Le micro est bloqué. Autorise-le dans les réglages du site (l’icône à gauche de l’adresse).',
  'service-not-allowed': 'La dictée est désactivée sur ce navigateur. Essaie avec Chrome.',
  'audio-capture': 'Aucun micro disponible. Une autre application l’utilise peut-être.',
  network: 'La dictée a besoin d’Internet, et la connexion ne répond pas.',
  'language-not-supported': 'La dictée en français n’est pas installée sur ce téléphone.'
};

/**
 * Rassemble les résultats de la reconnaissance. Chrome sur Android renvoie des résultats qui se répètent
 * (« bonjour », « bonjour Shadow »…) là où Chrome sur ordinateur renvoie des morceaux qui se suivent.
 */
export function assembler(resultats) {
  let texte = '';
  for (const r of resultats) {
    const t = r[0].transcript.trim();
    if (!t || texte.toLowerCase().endsWith(t.toLowerCase())) continue;
    texte = t.toLowerCase().startsWith(texte.toLowerCase()) ? t : `${texte} ${t}`;
  }
  return texte;
}

/** Une prise de parole. surFin est appelée une seule fois, avec { texte, erreur }. */
export class Dictee {
  constructor({ surTexte = () => {}, surFin }) {
    this.texte = '';
    this.erreur = '';
    let fini = false;
    this._terminer = () => {
      if (fini) return;
      fini = true;
      clearTimeout(this._garde);
      surFin({ texte: this.texte, erreur: this.erreur });
    };
    this._muet = () => { fini = true; clearTimeout(this._garde); };
    const r = this._r = new Reconnaissance();
    r.lang = 'fr-FR';
    r.interimResults = true;
    r.continuous = false;
    r.onresult = e => { if (!fini) { this.texte = assembler(e.results); surTexte(this.texte); } };
    r.onerror = e => { this.erreur = ERREURS[e.error] || ''; };  // « no-speech » : un simple silence
    r.onend = this._terminer;
  }

  ouvrir() {
    try { this._r.start(); } catch { this.erreur = 'Le micro n’a pas voulu s’ouvrir. Réessaie.'; setTimeout(this._terminer); }
    return this;
  }

  /** Termine et garde ce qui a été dit. */
  finir() {
    this._r.stop();
    this._garde = setTimeout(this._terminer, 2500);  // certains téléphones oublient de prévenir
  }

  /** Coupe le micro sans rien garder. */
  annuler() { this._muet(); this._r.abort(); }
}

export class Lecture {
  constructor() {
    this.voix = '';
    this.vitesse = 1;
    this.surSyllabe = () => {};
    this._tour = 0;
  }

  voixFrancaises() {
    if (!lecturePossible()) return [];
    return speechSynthesis.getVoices().filter(v => /^fr\b/i.test(v.lang))
      .sort((a, b) => /FR$/i.test(b.lang) - /FR$/i.test(a.lang) || b.localService - a.localService || a.name.localeCompare(b.name));
  }

  /** À appeler pendant un appui : sans cela, le navigateur peut refuser de parler ensuite. */
  debloquer() { if (lecturePossible() && !speechSynthesis.speaking) speechSynthesis.speak(new SpeechSynthesisUtterance('')); }

  /** Lit tout le texte. Se termine à la fin, ou dès que couper() est appelée. */
  async dire(texte) {
    if (!lecturePossible()) return;
    this.couper();
    const tour = this._tour;
    const voix = this.voixFrancaises().find(v => v.voiceURI === this.voix) || this.voixFrancaises()[0];
    await new Promise(r => setTimeout(r, 60));  // Chrome perd une phrase dite juste après une coupure
    for (const p of phrases(texte)) {
      if (tour !== this._tour) return;
      await this._phrase(p, voix);
    }
  }

  _phrase(texte, voix) {
    return new Promise(fini => {
      const u = this._enCours = new SpeechSynthesisUtterance(texte);  // gardée ici : sinon Chrome l'oublie en route
      u.lang = voix?.lang || 'fr-FR';
      if (voix) u.voice = voix;
      u.rate = this.vitesse;
      const garde = setTimeout(() => { speechSynthesis.cancel(); fini(); }, 5000 + texte.length * 140 / this.vitesse);
      u.onend = u.onerror = () => { clearTimeout(garde); fini(); };
      u.onstart = u.onboundary = () => this.surSyllabe();
      speechSynthesis.speak(u);
    });
  }

  couper() { this._tour++; if (lecturePossible()) speechSynthesis.cancel(); }
}
