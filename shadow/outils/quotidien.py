"""Mémoire, listes, brouillons et questions à Aurum."""

import threading
import time

from ..commun import ecrire, lire, nom_sur, une_ligne
from . import ErreurOutil, Outil, QuestionPourAurum

_verrou = threading.Lock()


def _fichier(ctx, liste):
    return ctx.config.dossier / "listes" / f"{nom_sur(str(liste))}.md"


def _elements(fichier):
    return [l[2:].strip() for l in lire(fichier).splitlines() if l.startswith("- ")]


def memoriser(ctx, fait, sujet="divers"):
    try:
        nouveau = ctx.memoire.ajouter(str(fait), str(sujet))
    except ValueError as e:
        raise ErreurOutil(str(e)) from None
    return "C'est retenu." if nouveau else "Je le savais déjà."


def chercher_memoire(ctx, mots):
    trouves = ctx.memoire.chercher(str(mots))[:30]
    return "\n".join(f"- [{s}] {l}" for s, l in trouves) or "Rien dans ma mémoire à ce sujet."


def lire_journal(ctx, jour=""):
    try:
        return ctx.journal.lire(str(jour), 5000) or "Journal vide ce jour-là."
    except ValueError as e:
        raise ErreurOutil(str(e)) from None


def voir_liste(ctx, liste=""):
    if not liste:
        dossier = ctx.config.dossier / "listes"
        noms = sorted(f.stem for f in dossier.glob("*.md")) if dossier.is_dir() else []
        return "Listes : " + ", ".join(noms) if noms else "Aucune liste."
    elements = _elements(_fichier(ctx, liste))
    return "\n".join(f"- {e}" for e in elements) or "Cette liste est vide ou n'existe pas."


def ajouter_liste(ctx, liste, element):
    element = une_ligne(element)
    if not element:
        raise ErreurOutil("élément vide")
    f = _fichier(ctx, liste)
    with _verrou:
        ecrire(f, (lire(f) or f"# {une_ligne(liste, 60)}\n\n") + f"- {element}\n")
    return f"Ajouté à la liste « {liste} » : {element}"


def retirer_liste(ctx, liste, element):
    f = _fichier(ctx, liste)
    voulu = une_ligne(element).casefold()
    with _verrou:
        lignes = lire(f).splitlines()
        for i, l in enumerate(lignes):
            if l.startswith("- ") and l[2:].strip().casefold() == voulu:
                del lignes[i]
                ecrire(f, "\n".join(lignes) + "\n")
                return f"Retiré de la liste « {liste} » : {element}"
    raise ErreurOutil("élément introuvable : regarde d'abord la liste avec voir_liste")


def ecrire_brouillon(ctx, titre, texte):
    f = ctx.config.dossier / "brouillons" / f"{time.strftime('%Y%m%d-%H%M%S')}-{nom_sur(str(titre))}.md"
    ecrire(f, f"# {une_ligne(titre)}\n\n{texte}\n")
    return f"Brouillon enregistré dans {f}. Rien n'est publié ni envoyé."


def demander_a_aurum(ctx, question):
    if not str(question).strip():
        raise ErreurOutil("question vide")
    raise QuestionPourAurum(str(question).strip())


OUTILS = [
    Outil("memoriser", "Retient un fait durable (jamais un mot de passe ni un code).", memoriser,
          {"fait": "une phrase complète", "sujet": "un mot, par exemple famille ou travail"}, ("sujet",), "local"),
    Outil("chercher_memoire", "Cherche dans la mémoire longue.", chercher_memoire, {"mots": "les mots clés"},
          effet="lecture"),
    Outil("lire_journal", "Relit le journal d'un jour.", lire_journal, {"jour": "AAAA-MM-JJ, vide pour aujourd'hui"},
          ("jour",), "lecture"),
    Outil("voir_liste", "Montre une liste, ou le nom de toutes les listes.", voir_liste, {"liste": "nom de la liste"},
          ("liste",), "lecture"),
    Outil("ajouter_liste", "Ajoute un élément à une liste (courses, tâches…).", ajouter_liste,
          {"liste": "nom de la liste", "element": "ce qu'il faut ajouter"}, effet="local"),
    Outil("retirer_liste", "Retire un élément d'une liste.", retirer_liste,
          {"liste": "nom de la liste", "element": "l'élément exact"}, effet="local"),
    Outil("ecrire_brouillon", "Enregistre un brouillon ou un résumé dans un fichier local.", ecrire_brouillon,
          {"titre": "le titre", "texte": "le contenu"}, effet="local"),
    Outil("demander_a_aurum", "Pose une question à Aurum quand il faut une décision ou qu'il manque une information. "
          "La tâche attend sa réponse.", demander_a_aurum, {"question": "la question complète"}, effet="local"),
]
