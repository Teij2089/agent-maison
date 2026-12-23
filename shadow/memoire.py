"""La mémoire longue : des faits durables, rangés par sujet dans des fichiers Markdown."""

import re
import threading
import time
import unicodedata
from pathlib import Path

from .commun import Masqueur, ecrire, lire, nom_sur, une_ligne

_VIDES = set(
    "le la les un une des de du et ou a au aux en dans sur pour par avec est sont il elle je tu on nous vous "
    "que qui quoi quel quelle ce cette ces mon ma mes ton ta tes son sa ses ne pas plus me te se".split()
)


def mots(texte: str) -> set[str]:
    plat = unicodedata.normalize("NFKD", texte.lower())
    plat = "".join(c for c in plat if not unicodedata.combining(c))
    return {m.rstrip("sx") or m for m in re.findall(r"\w{2,}", plat) if m not in _VIDES}


class Memoire:
    def __init__(self, dossier: Path, masquer=None):
        self.dossier = Path(dossier)
        self.masquer = masquer or Masqueur()
        self._verrou = threading.Lock()

    def faits(self) -> list[tuple[str, str]]:
        """Tous les faits : (sujet, ligne). Aurum peut aussi écrire ces fichiers à la main."""
        trouves = []
        if self.dossier.is_dir():
            for f in sorted(self.dossier.glob("*.md")):
                for ligne in lire(f).splitlines():
                    ligne = ligne.strip()
                    if ligne and not ligne.startswith("#"):
                        trouves.append((f.stem, ligne.removeprefix("- ")))
        return trouves

    def ajouter(self, fait: str, sujet: str = "divers") -> bool:
        """Ajoute un fait. Renvoie False s'il est déjà connu. Refuse les secrets."""
        fait = une_ligne(fait, 1000)
        if not fait:
            raise ValueError("fait vide")
        if self.masquer.contient_secret(fait):
            raise ValueError("ce fait contient un code ou un mot de passe : je ne le retiens pas")
        with self._verrou:
            for _, connu in self.faits():
                if re.sub(r" \(noté le [\d-]+\)$", "", connu).casefold() == fait.casefold():
                    return False
            fichier = self.dossier / f"{nom_sur(sujet)}.md"
            texte = lire(fichier) or f"# {une_ligne(sujet, 60) or 'divers'}\n"
            ecrire(fichier, texte.rstrip("\n") + f"\n- {fait} (noté le {time.strftime('%Y-%m-%d')})\n")
        return True

    def chercher(self, question: str) -> list[tuple[str, str]]:
        """Les faits qui ont au moins un mot commun avec la question, les plus proches d'abord."""
        q = mots(question)
        notes = [(len(q & mots(f"{s} {l}")), s, l) for s, l in self.faits()]
        return [(s, l) for n, s, l in sorted(notes, key=lambda x: -x[0]) if n]

    def pour_prompt(self, question: str, maxi: int) -> str:
        """La mémoire à relire avant de répondre : tout si ça tient, sinon le plus utile d'abord."""
        tous = self.faits()
        if sum(len(s) + len(l) + 6 for s, l in tous) > maxi:
            utiles = self.chercher(question)
            vus = set(utiles)
            # Puis les faits les plus récemment ajoutés de chaque fichier.
            tous = utiles + [f for f in reversed(tous) if f not in vus]
        lignes, taille, oublies = [], 0, 0
        for s, l in tous:
            ligne = f"- [{s}] {l}"
            if taille + len(ligne) + 1 > maxi:
                oublies += 1
                continue
            lignes.append(ligne)
            taille += len(ligne) + 1
        if oublies:
            lignes.append(f"({oublies} autres faits non affichés : utilise l'outil chercher_memoire.)")
        return "\n".join(lignes)
