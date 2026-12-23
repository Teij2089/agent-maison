"""Le journal du jour : une ligne horodatée par action, dans un fichier Markdown par jour."""

import re
import threading
import time
from pathlib import Path

from .commun import Masqueur, lire, une_ligne


class Journal:
    def __init__(self, dossier: Path, masquer=None):
        self.dossier = Path(dossier)
        self.masquer = masquer or Masqueur()
        self._verrou = threading.Lock()

    def noter(self, genre: str, texte: str) -> None:
        # Une seule ligne par action : un texte extérieur ne peut pas forger une fausse entrée.
        ligne = f"- {time.strftime('%H:%M:%S')} [{une_ligne(genre, 30)}] {une_ligne(self.masquer(texte))}\n"
        fichier = self.dossier / f"{time.strftime('%Y-%m-%d')}.md"
        with self._verrou:
            self.dossier.mkdir(parents=True, exist_ok=True)
            nouveau = not fichier.exists()
            with open(fichier, "a", encoding="utf-8") as f:
                if nouveau:
                    f.write(f"# Journal du {time.strftime('%Y-%m-%d')}\n\n")
                f.write(ligne)

    def lire(self, jour: str = "", maxi: int = 0) -> str:
        """Le journal d'un jour (AAAA-MM-JJ, aujourd'hui par défaut), éventuellement sa seule fin."""
        jour = jour or time.strftime("%Y-%m-%d")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", jour):
            raise ValueError("date attendue au format AAAA-MM-JJ")
        texte = lire(self.dossier / f"{jour}.md")
        if maxi and len(texte) > maxi:
            texte = texte[-maxi:]
            texte = texte[texte.find("\n") + 1 :]
        return texte
