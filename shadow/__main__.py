"""Commandes : python -m shadow [discuter|parler|web|travailler|entrainer|etat|pause|reprendre|valider|refuser]"""

import argparse
import sys
import time
from pathlib import Path

from .commun import Verrou
from .config import Config
from .service import Shadow

AIDE = "Commandes : /difficile <message>, /etat, /pause, /reprendre, /oui <id>, /non <id>, /quitter"


def afficher_etat(s: Shadow) -> None:
    e = s.canal.lire_etat()
    print(f"État : {e.get('etat', '?')}{' (en pause)' if s.en_pause() else ''} — {e.get('detail', '')}")
    print("Téléphone :", "réglé" if s.config.phone_url else "PAS RÉGLÉ (PHONE_BRAIN_URL)")
    print("Gemini    :", "réglé" if s.config.gemini_cle else "PAS RÉGLÉ (GEMINI_API_KEY)")
    print("Données   :", s.config.dossier)
    print("Partage   :", s.config.partage)
    for v in s.validations.liste():
        print(f"À valider : {v['id']} — {v['outil']} {v['arguments']}")


def discuter(s: Shadow) -> None:
    print("Shadow est là. " + AIDE)
    while True:
        try:
            ligne = input("\nAnthony > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        commande, _, reste = ligne.partition(" ")
        if commande in ("/quitter", "/q"):
            return
        elif commande == "/etat":
            afficher_etat(s)
        elif commande in ("/pause", "/reprendre"):
            s.mettre_en_pause(commande == "/pause")
            print("Shadow > " + ("Je suis en pause." if s.en_pause() else "C'est reparti."))
        elif commande in ("/oui", "/non"):
            print("Shadow > " + s.decider(reste.strip(), commande == "/oui", "Anthony"))
        elif commande == "/difficile" and reste.strip():
            print("Shadow > " + s.discuter(reste, difficile=True))
        elif commande.startswith("/"):
            print(AIDE)
        elif ligne:
            print("Shadow > " + s.discuter(ligne))


def parler(s: Shadow) -> None:
    """Le mode discussion rapide, avec le temps de chaque réponse : pratique pour juger le téléphone."""
    print("Discussion rapide avec Shadow (ligne vide pour quitter).")
    while True:
        try:
            ligne = input("\nAnthony > ").strip()
        except (EOFError, KeyboardInterrupt):
            ligne = ""
        if not ligne:
            return print()
        debut = time.monotonic()
        reponse, _, _ = s.converser(ligne)
        if reponse is None:
            reponse = "(vrai travail : à demander avec « python3 -m shadow discuter »)"
        print(f"Shadow > {reponse}\n         ({time.monotonic() - debut:.0f} s, {s.cerveaux.dernier or 'aucun cerveau'})")


def travailler(s: Shadow, une_fois: bool) -> None:
    verrou = Verrou(s.config.dossier / "travail.verrou")
    if not verrou.prendre():
        sys.exit("Shadow travaille déjà (page web ou autre fenêtre ouverte).")
    print("Shadow surveille", s.canal.reception, "(Ctrl+C pour arrêter)")
    try:
        while True:
            fait = s.travailler_une_fois()
            if not fait:
                if une_fois:
                    return
                time.sleep(3)
    except KeyboardInterrupt:
        print()
    finally:
        verrou.rendre()


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="shadow", description="Shadow, l'agent maison.")
    c = p.add_subparsers(dest="commande")
    c.add_parser("discuter", help="discuter ici (par défaut)")
    c.add_parser("parler", help="discussion rapide, un seul passage dans le modèle")
    c.add_parser("web", help="ouvrir la page web et travailler en fond")
    t = c.add_parser("travailler", help="traiter les consignes d'Aurum et les routines, sans page web")
    t.add_argument("--une-fois", action="store_true", help="vider la boîte de réception puis s'arrêter")
    e = c.add_parser("entrainer", help="faire un fichier d'exercices")
    e.add_argument("fichier", type=Path)
    e.add_argument("--sortie", type=Path)
    for nom, aide in (("etat", "voir l'état"), ("pause", "mettre en pause"), ("reprendre", "relancer")):
        c.add_parser(nom, help=aide)
    for nom in ("valider", "refuser"):
        c.add_parser(nom, help=f"{nom} une demande").add_argument("id")
    a = p.parse_args(argv)
    s = Shadow(Config.depuis_env())

    if a.commande in (None, "discuter"):
        discuter(s)
    elif a.commande == "parler":
        parler(s)
    elif a.commande == "web":
        from .web import creer_serveur

        serveur = creer_serveur(s)
        print(f"Page de Shadow : http://{s.config.web_hote}:{s.config.web_port}  (Ctrl+C pour arrêter)")
        try:
            serveur.serve_forever()
        except KeyboardInterrupt:
            print()
    elif a.commande == "travailler":
        travailler(s, a.une_fois)
    elif a.commande == "entrainer":
        from .entrainement import entrainer_fichier

        try:
            print("Résultats :", entrainer_fichier(s, a.fichier, a.sortie))
        except (FileNotFoundError, ValueError) as err:
            sys.exit(f"Impossible : {err}")
    elif a.commande == "etat":
        afficher_etat(s)
    elif a.commande in ("pause", "reprendre"):
        s.mettre_en_pause(a.commande == "pause")
        print("En pause." if s.en_pause() else "Relancé.")
    else:
        print(s.decider(a.id, a.commande == "valider", "Anthony"))


if __name__ == "__main__":
    main()
