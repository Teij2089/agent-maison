"""Faux cerveaux et dossier temporaire pour les tests. Aucun vrai modèle n'est appelé."""

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from shadow.cerveau import ErreurCerveau, Selecteur
from shadow.config import Config
from shadow.service import Shadow

OK = '{"correct": true, "problemes": [], "doutes": []}'
PLAN = '{"bavardage": false, "etapes": ["Lire", "Répondre"]}'


def outil(nom, **arguments):
    return json.dumps({"outil": nom, "arguments": arguments}, ensure_ascii=False)


class FauxCerveau:
    """Répond avec les textes prévus, dans l'ordre. Une exception prévue est levée."""

    def __init__(self, nom="téléphone", reponses=(), externe=False):
        self.nom, self.reponses, self.externe, self.appels = nom, list(reponses), externe, []

    def demander(self, messages, temperature=0.4):
        self.appels.append(json.loads(json.dumps(messages)))
        if not self.reponses:
            raise ErreurCerveau("plus de réponse prévue")
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class CasShadow(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dossier = Path(d.name)

    def shadow(self, *reponses, renforts=(), outils=None, **reglages):
        self.tel = FauxCerveau("téléphone", reponses)
        config = Config(dossier=self.dossier / "maison", **reglages)
        s = Shadow(config, Selecteur(self.tel, renforts), outils)
        s.cerveaux.journal, s.cerveaux.masquer = s.journal, s.masquer
        return s

    def deposer(self, s, nom, texte):
        f = s.canal.reception / nom
        f.write_text(texte, encoding="utf-8")
        os.utime(f, (time.time() - 10,) * 2)

    def envoi(self, s, nom):
        return (s.canal.envoi / nom).read_text(encoding="utf-8")
