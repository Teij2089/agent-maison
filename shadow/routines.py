"""Routines planifiées, écrites dans routines.md : « - 07:30 | tous | Fais le point du matin »."""

import json
import re
import time
from pathlib import Path

from .commun import ecrire, lire

JOURS = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
RETARD_MAXI = 3 * 60  # minutes : au-delà, une routine manquée attend le lendemain

EXEMPLE = """# Routines de Shadow

Une routine par ligne : heure | jours | consigne.
Jours : tous, semaine, week-end, ou une liste comme « lun, mer, ven ».
Enlever le « # » du début de ligne pour activer l'exemple.

# - 07:30 | tous | Fais le point du matin : la date, ma liste « taches », et mes e-mails non lus s'ils sont branchés.
"""


def _jours(texte: str) -> set[int]:
    texte = texte.strip().lower()
    if texte in ("tous", "tous les jours", ""):
        return set(range(7))
    if texte == "semaine":
        return set(range(5))
    if texte in ("week-end", "weekend"):
        return {5, 6}
    return {JOURS.index(j.strip()[:3]) for j in texte.split(",") if j.strip()[:3] in JOURS}


class Routines:
    def __init__(self, dossier: Path):
        self.fichier = Path(dossier) / "routines.md"
        self.suivi = Path(dossier) / "routines-faites.json"

    def liste(self) -> list[tuple[int, set, str]]:
        trouvees = []
        for ligne in lire(self.fichier).splitlines():
            m = re.match(r"\s*-\s*(\d{1,2})[:h](\d{2})\s*\|([^|]*)\|(.+)", ligne)
            if m and int(m[1]) < 24 and int(m[2]) < 60:
                trouvees.append((int(m[1]) * 60 + int(m[2]), _jours(m[3]), m[4].strip()))
        return trouvees

    def _faites(self) -> dict:
        try:
            d = json.loads(lire(self.suivi))
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    def a_faire(self, quand=None) -> list[str]:
        t = quand or time.localtime()
        minute, jour = t.tm_hour * 60 + t.tm_min, time.strftime("%Y-%m-%d", t)
        faites = self._faites()
        return [
            texte for heure, jours, texte in self.liste()
            if t.tm_wday in jours and 0 <= minute - heure <= RETARD_MAXI and faites.get(f"{heure}|{texte}") != jour
        ]

    def marquer(self, texte: str, quand=None) -> None:
        jour = time.strftime("%Y-%m-%d", quand or time.localtime())
        faites = {c: j for c, j in self._faites().items() if j == jour}
        t = quand or time.localtime()
        minute = t.tm_hour * 60 + t.tm_min
        for heure, _, autre in self.liste():
            if autre == texte and 0 <= minute - heure <= RETARD_MAXI:
                faites[f"{heure}|{texte}"] = jour
        ecrire(self.suivi, json.dumps(faites, ensure_ascii=False, indent=2))
