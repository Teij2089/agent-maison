// Le déroulé d'un appel, tour par tour. Aucun affichage ici : la page suit les changements de phase.
//
//   ecoute -> reflexion -> parole -> ecoute …        veille : micro fermé, un appui le rouvre.

const SILENCES_MAXI = 2;  // après deux silences, le micro ne se rouvre plus tout seul

export class Appel {
  /**
   * @param ouvrirDictee ({surTexte, surFin}) => { finir(), annuler() }
   * @param lecture      { dire(texte): Promise, couper() }
   * @param envoyer      (texte) => void
   * @param surPhase     (phase, message) => void
   * @param surTexte     (texte) => void : ce qu'Anthony est en train de dire
   */
  constructor({ ouvrirDictee, lecture, envoyer, surPhase, surTexte = () => {}, delai = 300 }) {
    Object.assign(this, { ouvrirDictee, lecture, envoyer, surPhase, surTexte, delai });
    this.phase = 'fini';
    this.aDire = [];
    this.silences = 0;
    this.entendu = '';
  }

  _passer(phase, message = '') { this.phase = phase; this.surPhase(phase, message); }

  demarrer() { this.aDire = []; this.silences = 0; this._ecouter(); }

  _ecouter() {
    clearTimeout(this._rouvrir);
    this.entendu = '';
    this._passer('ecoute');
    const dictee = this.dictee = this.ouvrirDictee({
      surTexte: t => { if (dictee === this.dictee) { this.entendu = t; this.surTexte(t); } },
      surFin: r => { if (dictee === this.dictee) this._entendu(r); }
    });
  }

  _entendu({ texte, erreur }) {
    this.dictee = null;
    if (texte) {
      this.silences = 0;
      this.envoyer(texte);
      return this.aDire.length ? this._parler() : this._passer('reflexion');
    }
    if (this.aDire.length) return this._parler();
    if (erreur) return this._passer('veille', erreur);
    if (++this.silences >= SILENCES_MAXI) return this._passer('veille');
    this._rouvrir = setTimeout(() => this._ecouter(), this.delai);
  }

  /** Un message de Shadow arrive. On ne coupe jamais la parole à Anthony. */
  recevoir(texte) {
    if (this.phase === 'fini') return;
    this.aDire.push(texte);
    if (this.phase === 'reflexion' || this.phase === 'veille' || (this.phase === 'ecoute' && !this.entendu)) this._parler();
  }

  async _parler() {
    clearTimeout(this._rouvrir);
    this._fermerMicro();
    this._passer('parole');
    const tour = this._tour = {};
    while (this.aDire.length) {
      await this.lecture.dire(this.aDire.shift());
      if (this._tour !== tour) return;  // interrompu ou raccroché
    }
    this.silences = 0;
    this._ecouter();
  }

  /** Le gros bouton : envoyer tout de suite, couper la parole à Shadow, ou rouvrir le micro. */
  toucher() {
    if (this.phase === 'ecoute') return this.dictee?.finir();
    if (this.phase === 'fini') return;
    this._tour = null;
    this.aDire = [];
    this.silences = 0;
    this.lecture.couper();
    this._ecouter();
  }

  /** L'écran s'est éteint ou une autre application est passée devant : Android a coupé le micro. */
  suspendre() {
    if (this.phase !== 'ecoute') return;
    clearTimeout(this._rouvrir);
    this._fermerMicro();
    this._passer('veille');
  }

  _fermerMicro() { const d = this.dictee; this.dictee = null; d?.annuler(); }

  raccrocher() {
    clearTimeout(this._rouvrir);
    this._tour = null;
    this.aDire = [];
    this._fermerMicro();
    this.lecture.couper();
    this._passer('fini');
  }
}
