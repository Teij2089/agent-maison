// Le texte de Shadow, pour l'œil (un Markdown minimal) et pour l'oreille (des phrases à lire).

const EN_LIGNE = /\*\*(.+?)\*\*|`([^`]+)`|(https?:\/\/[^\s<>"'`]+)/g;

function morceaux(ligne) {
  const sortie = [];
  let fin = 0;
  for (const m of ligne.matchAll(EN_LIGNE)) {
    if (m.index > fin) sortie.push({ genre: 'texte', v: ligne.slice(fin, m.index) });
    fin = m.index + m[0].length;
    if (m[1]) sortie.push({ genre: 'gras', v: m[1] });
    else if (m[2]) sortie.push({ genre: 'code', v: m[2] });
    else {
      const lien = m[3].replace(/[.,;:!?)\]»]+$/, '');
      sortie.push({ genre: 'lien', v: lien });
      fin -= m[3].length - lien.length;
    }
  }
  if (fin < ligne.length) sortie.push({ genre: 'texte', v: ligne.slice(fin) });
  return sortie;
}

/** Découpe un texte en paragraphes et en listes. Rien n'est interprété comme du HTML. */
export function blocs(texte) {
  const sortie = [];
  let ouvert = null;
  for (const brute of String(texte).split('\n')) {
    const ligne = brute.trim();
    if (!ligne) { ouvert = null; continue; }
    const puce = ligne.match(/^[-*•]\s+(.*)/), numero = ligne.match(/^(\d{1,3})[.)]\s+(.*)/), titre = ligne.match(/^#{1,6}\s+(.*)/);
    const genre = puce ? 'puces' : numero ? 'numeros' : 'paragraphe';
    if (titre) { sortie.push({ genre: 'titre', lignes: [morceaux(titre[1])] }); ouvert = null; continue; }
    if (!ouvert || ouvert.genre !== genre) {
      ouvert = { genre, lignes: [] };
      if (numero) ouvert.debut = Number(numero[1]);
      sortie.push(ouvert);
    }
    ouvert.lignes.push(morceaux(puce ? puce[1] : numero ? numero[2] : ligne));
  }
  return sortie;
}

/** Ce qui se lit à voix haute : ni symboles, ni émojis, ni adresses. */
export function pourLaVoix(texte) {
  return String(texte)
    .replace(/https?:\/\/\S+/g, 'un lien')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*•]\s+/gm, '')
    .replace(/[*_`~|<>]+/g, ' ')
    .replace(/[\p{Extended_Pictographic}\u{FE0F}\u{200D}\u{1F3FB}-\u{1F3FF}]/gu, '')
    .replace(/[ \t]+/g, ' ')
    .replace(/ ?\n\s*/g, '\n')
    .trim();
}

/** Phrases courtes : Chrome coupe les lectures trop longues, et on peut interrompre entre deux. */
export function phrases(texte, maxi = 180) {
  const sortie = [];
  for (const p of pourLaVoix(texte).split(/(?<=[.!?…])\s+|\n/)) {
    let reste = p.trim();
    const dernier = sortie[sortie.length - 1];
    if (dernier && dernier.length + reste.length < 60) { sortie[sortie.length - 1] = `${dernier} ${reste}`.trim(); continue; }
    while (reste.length > maxi) {
      const coupe = Math.max(reste.lastIndexOf(', ', maxi), reste.lastIndexOf(' : ', maxi)) + 1 || reste.lastIndexOf(' ', maxi) + 1 || maxi;
      sortie.push(reste.slice(0, coupe).trim());
      reste = reste.slice(coupe).trim();
    }
    if (/[\p{L}\p{N}]/u.test(reste)) sortie.push(reste);
  }
  return sortie;
}
