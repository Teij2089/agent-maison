"""Mode entraînement : lire des exercices, y répondre, écrire les réponses pour correction par Aurum."""

import re
import time
from pathlib import Path

from .commun import ecrire, horodatage, lire


def lire_exercices(texte: str) -> list[dict]:
    """Un exercice par titre « ## ». « [difficile] » dans le titre demande le cerveau de renfort."""
    morceaux = re.split(r"^##[ \t]+(.+)$", texte, flags=re.M)
    exercices = [
        {
            "titre": titre.replace("[difficile]", "").strip(),
            "enonce": enonce.strip(),
            "difficile": "[difficile]" in titre,
        }
        for titre, enonce in zip(morceaux[1::2], morceaux[2::2])
    ]
    if not exercices and texte.strip():
        exercices = [{"titre": "Exercice unique", "enonce": texte.strip(), "difficile": False}]
    return exercices


def entrainer(shadow, texte: str, sortie: Path | None = None) -> str:
    """Exécute chaque exercice isolément. Écrit le fichier au fur et à mesure."""
    from .agent import EnPause
    from .cerveau import AucunCerveau

    exercices = lire_exercices(texte)
    rendu = [f"# Résultats d'entraînement de Shadow — {horodatage()}\n\n{len(exercices)} exercice(s)."]
    for i, ex in enumerate(exercices, 1):
        shadow.journal.noter("entraînement", f"exercice {i}/{len(exercices)} : {ex['titre']}")
        debut = time.monotonic()
        cerveau = "aucun"
        try:
            # Contexte d'entraînement : lecture seule, rien n'entre dans la vraie mémoire ni les listes.
            r = shadow.agent.traiter(ex["enonce"] or ex["titre"], shadow.contexte(entrainement=True), ex["difficile"])
            reponse, cerveau = r.complet(), r.cerveau
        except AucunCerveau as e:
            reponse = f"PAS DE RÉPONSE : aucun cerveau disponible ({e})."
        except EnPause:
            rendu.append("Entraînement interrompu : Shadow a été mis en pause.")
            break
        except Exception as e:
            reponse = f"PAS DE RÉPONSE : panne ({type(e).__name__})."
        rendu.append(
            f"## {i}. {ex['titre']}\n\n**Énoncé**\n\n{ex['enonce']}\n\n**Réponse de Shadow**\n\n{reponse}\n\n"
            f"_Cerveau : {cerveau} — {time.monotonic() - debut:.0f} s_\n\n**Correction d'Aurum**\n\n(à remplir)"
        )
        if sortie:
            ecrire(sortie, "\n\n".join(rendu) + "\n")
    resultat = "\n\n".join(rendu) + "\n"
    if sortie:
        ecrire(sortie, resultat)
    return resultat


def entrainer_fichier(shadow, entree: Path, sortie: Path | None = None) -> Path:
    if not entree.is_file():
        raise FileNotFoundError(entree)
    sortie = sortie or shadow.config.dossier / "entrainement" / f"{entree.stem}.resultats-{time.strftime('%Y%m%d-%H%M%S')}.md"
    if sortie.resolve() == entree.resolve():
        raise ValueError("le fichier de résultats doit être différent du fichier d'exercices")
    entrainer(shadow, lire(entree), sortie)
    return sortie
