"""Petites fonctions partagées : écriture sûre, masquage des secrets, verrou."""

import os
import re
import tempfile
import time
from pathlib import Path

MASQUE = "[secret masqué]"
_MOTIFS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"\b(?:sk|ghp|gho|ghs|github_pat|xox[abp])[-_][0-9A-Za-z_\-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
]
# « mot de passe : xyz », « code d'accès = 1234 »… : on garde l'étiquette, on masque la valeur.
_ETIQUETTE = re.compile(
    r"(?i)\b(mots? de passe|password|mdp|code d['’]acc[èe]s|code pin|code wi-?fi|cl[ée] (?:api|wi-?fi)|api[ _-]?key)"
    r"(\s*(?:[:=]|\best\b)\s*)([^\s,;\"]+)"
)


class Masqueur:
    """Retire les secrets de tout texte écrit, affiché ou envoyé à un modèle."""

    def __init__(self, secrets=()):
        self.secrets = sorted({s for s in secrets if len(s) >= 6}, key=len, reverse=True)

    def __call__(self, texte: str) -> str:
        texte = str(texte)
        for s in self.secrets:
            texte = texte.replace(s, MASQUE)
        for m in _MOTIFS:
            texte = m.sub(MASQUE, texte)
        return _ETIQUETTE.sub(lambda m: m[0] if m[3].startswith("[secret") else m[1] + m[2] + MASQUE, texte)

    def contient_secret(self, texte: str) -> bool:
        return self(texte) != str(texte)


def ecrire(fichier: Path, texte: str) -> None:
    """Écriture atomique : personne ne peut lire un fichier à moitié écrit."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=fichier.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texte)
        os.replace(tmp, fichier)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def lire(fichier: Path) -> str:
    return fichier.read_text(encoding="utf-8-sig", errors="replace") if fichier.is_file() else ""


def une_ligne(texte: str, maxi: int = 500) -> str:
    texte = " ".join(str(texte).split())
    return texte if len(texte) <= maxi else texte[: maxi - 1] + "…"


def nom_sur(texte: str, defaut: str = "divers") -> str:
    """Transforme un texte libre en nom de fichier sans danger."""
    nom = re.sub(r"[^\w\-]+", "-", texte.strip().lower()).strip("-_")[:60]
    return nom or defaut


class Verrou:
    """Verrou entre processus : un seul Shadow travaille à la fois sur les consignes."""

    def __init__(self, fichier: Path):
        self.fichier = fichier
        self._f = None

    def prendre(self) -> bool:
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.fichier, "a+")
        try:
            if os.name == "nt":
                import msvcrt

                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._f = f
        return True

    def rendre(self) -> None:
        if self._f:
            self._f.close()
            self._f = None


def horodatage() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")
