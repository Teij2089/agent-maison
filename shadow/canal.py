"""Le canal avec Aurum : reception/ (ses consignes), envoi/ (mes comptes rendus), etat.json."""

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from .commun import ecrire, horodatage, lire, nom_sur

ETATS = ("en cours", "terminé", "bloqué")


@dataclass
class Consigne:
    nom: str
    texte: str
    champs: dict = field(default_factory=dict)
    fichier: Path | None = None

    @property
    def type(self) -> str:
        return self.champs.get("type", "tache").lower().replace("â", "a")

    @property
    def difficile(self) -> bool:
        return est_oui(self.champs.get("difficile", ""))


def est_oui(valeur: str) -> bool:
    return valeur.strip().lower() in ("oui", "o", "yes", "true", "1")


def analyser(nom: str, brut: str) -> Consigne:
    """En-tête facultatif entre deux lignes « --- », puis le texte de la consigne."""
    lignes = brut.strip().splitlines()
    champs = {}
    if lignes and lignes[0].strip() == "---":
        for i, ligne in enumerate(lignes[1:], 1):
            if ligne.strip() == "---":
                lignes = lignes[i + 1 :]
                break
            cle, sep, valeur = ligne.partition(":")
            if sep:
                champs[cle.strip().lower()] = valeur.strip()
        else:
            champs = {}
    return Consigne(nom, "\n".join(lignes).strip(), champs)


class Canal:
    AGE_MINIMAL = 2.0  # secondes : laisse à Aurum le temps de finir d'écrire son fichier

    def __init__(self, dossier: Path, masquer=str):
        self.dossier = Path(dossier)
        self.reception = self.dossier / "reception"
        self.envoi = self.dossier / "envoi"
        self.traites = self.dossier / "traites"
        self.masquer = masquer

    def preparer(self):
        for d in (self.reception, self.envoi, self.traites):
            d.mkdir(parents=True, exist_ok=True)
        if not (self.dossier / "etat.json").exists():
            self.etat("terminé")

    def consignes(self) -> list[Consigne]:
        """Les consignes en attente, les plus anciennes d'abord."""
        trouvees = []
        for f in self.reception.iterdir() if self.reception.is_dir() else []:
            try:
                if f.name.startswith(".") or f.suffix.lower() not in (".md", ".txt"):
                    continue
                if f.is_symlink() or not f.is_file():
                    continue
                date = f.stat().st_mtime
                if 0 <= time.time() - date < self.AGE_MINIMAL:
                    continue
                c = analyser(nom_sur(f.stem, "consigne"), lire(f))
            except OSError:
                continue
            c.fichier = f
            trouvees.append((date, f.name, c))
        return [c for _, _, c in sorted(trouvees, key=lambda t: t[:2])]

    def archiver(self, consigne: Consigne) -> None:
        self.traites.mkdir(parents=True, exist_ok=True)
        cible = self.traites / consigne.fichier.name
        if cible.exists():
            cible = self.traites / f"{consigne.fichier.stem}.{time.time_ns()}{consigne.fichier.suffix}"
        os.replace(consigne.fichier, cible)

    def deposer(self, nom: str, genre: str, texte: str, **champs) -> Path:
        """Dépose envoi/<nom>.<genre>.md. Une ancienne version est conservée, jamais écrasée."""
        fichier = self.envoi / f"{nom}.{genre}.md"
        if fichier.exists():
            os.replace(fichier, self.envoi / f"{nom}.{genre}.ancien-{time.time_ns()}.md")
        entete = {"type": genre, "tache": nom, "date": horodatage(), **champs}
        tete = "\n".join(f"{c}: {' '.join(str(v).split())}" for c, v in entete.items())
        ecrire(fichier, self.masquer(f"---\n{tete}\n---\n\n{texte.strip()}\n"))
        return fichier

    def etat(self, etat: str, tache: str = "", detail: str = "", **autres) -> None:
        assert etat in ETATS
        donnees = {
            "agent": "Shadow", "etat": etat, "tache": self.masquer(tache), "detail": self.masquer(detail),
            "maj": horodatage(), **autres,
        }
        ecrire(self.dossier / "etat.json", json.dumps(donnees, ensure_ascii=False, indent=2) + "\n")

    def lire_etat(self) -> dict:
        try:
            return json.loads(lire(self.dossier / "etat.json"))
        except ValueError:
            return {}
