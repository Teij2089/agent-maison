"""Le garde-fou : toute action sensible attend ici un « oui » d'Aurum ou d'Anthony."""

import json
import os
import re
import secrets
from pathlib import Path

from .commun import ecrire, horodatage, lire


class Validations:
    def __init__(self, dossier: Path, journal, prevenir=None):
        self.attente = Path(dossier) / "en_attente"
        self.decidees = Path(dossier) / "decidees"
        self.journal = journal
        self.prevenir = prevenir  # appelée avec chaque nouvelle demande (compte rendu à Aurum)

    def demander(self, outil: str, arguments: dict, raison: str = "") -> dict:
        demande = {
            "id": secrets.token_hex(4),
            "outil": outil,
            "arguments": arguments,
            "raison": raison,
            "date": horodatage(),
        }
        ecrire(self.attente / f"{demande['id']}.json", json.dumps(demande, ensure_ascii=False, indent=2))
        self.journal.noter("validation", f"demande {demande['id']} pour l'outil {outil}")
        if self.prevenir:
            self.prevenir(demande)
        return demande

    def liste(self) -> list[dict]:
        demandes = []
        if self.attente.is_dir():
            for f in self.attente.glob("*.json"):
                try:
                    demandes.append(json.loads(lire(f)))
                except ValueError:
                    continue
        return sorted(demandes, key=lambda d: d.get("date", ""))

    def decider(self, identifiant: str, accord: bool, par: str) -> dict | None:
        """Enregistre la décision. Renvoie la demande, ou None si elle n'existe pas (ou plus)."""
        if not re.fullmatch(r"[0-9a-f]{8}", identifiant):
            return None
        self.decidees.mkdir(parents=True, exist_ok=True)
        cible = self.decidees / f"{identifiant}.json"
        try:
            # Le déplacement ne réussit qu'une fois : une action n'est jamais exécutée deux fois.
            os.rename(self.attente / f"{identifiant}.json", cible)
        except OSError:
            return None
        demande = json.loads(lire(cible))
        demande.update(decision="oui" if accord else "non", par=par, date_decision=horodatage())
        ecrire(cible, json.dumps(demande, ensure_ascii=False, indent=2))
        self.journal.noter("validation", f"{identifiant} : {demande['decision']}, par {par}")
        return demande
