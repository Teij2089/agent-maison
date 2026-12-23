"""Les outils de Shadow.

Pour en ajouter un : créer un fichier dans ce dossier avec une liste OUTILS. Rien d'autre à modifier.

    from . import Outil

    def dire_bonjour(ctx, prenom):
        return f"Bonjour {prenom} !"

    OUTILS = [Outil("dire_bonjour", "Salue quelqu'un.", dire_bonjour, {"prenom": "le prénom"}, effet="lecture")]
"""

import importlib
import pkgutil
from dataclasses import dataclass, field
from typing import Callable

from ..commun import une_ligne


class ErreurOutil(Exception):
    """Un problème prévu, expliqué en français au modèle."""


class QuestionPourAurum(Exception):
    """La tâche ne peut pas continuer sans réponse d'Aurum."""


@dataclass
class Outil:
    nom: str
    description: str
    fonction: Callable
    parametres: dict = field(default_factory=dict)  # nom -> description
    facultatifs: tuple = ()
    # « lecture » : ne change rien. « local » : écrit seulement chez Anthony.
    # « externe » : envoie, publie, paie, modifie ailleurs -> validation TOUJOURS obligatoire.
    # Valeur par défaut volontairement prudente : un oubli bloque l'outil au lieu de le libérer.
    effet: str = "externe"
    reseau: bool = False  # interroge Internet : interdit une fois des e-mails lus
    prive: bool = False  # lit des données très personnelles : jamais pendant un entraînement
    disponible: Callable = lambda config: True


@dataclass
class Contexte:
    """Ce qu'un outil a le droit d'utiliser pendant une tâche."""

    config: object
    journal: object
    memoire: object
    entrainement: bool = False
    valide: bool = False  # True seulement quand une demande validée est exécutée
    externe_lu: bool = False  # du contenu extérieur (web, e-mail) a été lu
    prive: bool = False  # la tâche contient des e-mails : téléphone seulement, plus d'Internet
    emails_lus: bool = False  # la boîte mail a été ouverte pendant cette tâche
    actions: list = field(default_factory=list)  # ce qui a réellement été fait
    liens: set = field(default_factory=set)  # adresses que la tâche a le droit d'ouvrir


class Registre:
    def __init__(self, config, journal, memoire, validations, outils=None):
        self.config, self.journal, self.memoire, self.validations = config, journal, memoire, validations
        self.outils = {}
        for o in decouvrir() if outils is None else outils:
            if o.effet not in ("lecture", "local", "externe"):
                raise ValueError(f"effet inconnu pour l'outil {o.nom}")
            if o.nom in self.outils:
                raise ValueError(f"deux outils s'appellent {o.nom}")
            self.outils[o.nom] = o

    def utilisables(self, ctx) -> list[Outil]:
        return [
            o for o in self.outils.values()
            if o.disponible(self.config) and (not ctx.entrainement or (o.effet == "lecture" and not o.prive))
        ]

    def description(self, ctx) -> str:
        lignes = []
        for o in self.utilisables(ctx):
            args = ", ".join(f"{n}{' (facultatif)' if n in o.facultatifs else ''} : {d}" for n, d in o.parametres.items())
            lignes.append(f"- {o.nom} — {o.description}" + (f" Arguments : {args}." if args else ""))
        return "\n".join(lignes)

    def executer(self, nom: str, arguments: dict, ctx) -> str:
        """Lance un outil. Le garde-fou est ici, dans le code : le modèle ne peut pas le contourner."""
        o = self.outils.get(nom)
        if o is None or o not in self.utilisables(ctx):
            return f"Erreur : l'outil « {nom} » n'existe pas ou n'est pas disponible."
        if not isinstance(arguments, dict):
            return "Erreur : les arguments doivent être un objet JSON."
        inconnus = set(arguments) - set(o.parametres)
        manquants = set(o.parametres) - set(o.facultatifs) - set(arguments)
        if inconnus or manquants:
            return f"Erreur d'arguments. Manquants : {sorted(manquants)}. Inconnus : {sorted(inconnus)}."
        if o.reseau and ctx.prive:
            self.journal.noter("outil", f"{nom} refusé : des e-mails ont été lus dans cette tâche")
            return "Refusé : pas d'Internet après la lecture d'e-mails, pour que rien n'en sorte."
        # Un contenu extérieur a pu souffler cette idée : on ne la retient pas sans accord.
        a_valider = o.effet == "externe" or (nom == "memoriser" and ctx.externe_lu)
        if a_valider and not ctx.valide:
            d = self.validations.demander(nom, arguments)
            return f"PAS ENCORE FAIT. Demande de validation {d['id']} envoyée à Aurum et Anthony. Dis-le clairement."
        detail = "" if ctx.prive else " " + une_ligne(str(arguments), 200)
        try:
            resultat = str(o.fonction(ctx, **arguments))
        except QuestionPourAurum:
            self.journal.noter("outil", f"{nom}{detail}")
            raise
        except ErreurOutil as e:
            self.journal.noter("outil", f"{nom}{detail} -> erreur : {e}")
            return f"Erreur : {e}"
        except Exception as e:
            self.journal.noter("outil", f"{nom}{detail} -> panne {type(e).__name__}")
            return f"Erreur : l'outil est tombé en panne ({type(e).__name__})."
        if o.effet != "lecture":
            ctx.actions.append(une_ligne(f"{nom} {arguments}", 200))
        self.journal.noter("outil", f"{nom}{detail} -> fait")
        return resultat


def decouvrir() -> list[Outil]:
    outils = []
    for m in pkgutil.iter_modules(__path__):
        outils += getattr(importlib.import_module(f"{__name__}.{m.name}"), "OUTILS", [])
    return outils
