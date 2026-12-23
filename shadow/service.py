"""Shadow au complet : assemble la mémoire, les cerveaux, les outils et le canal avec Aurum."""

import collections
import json
import secrets
import shutil
import threading
import time

from .agent import Agent, EnPause
from .canal import Canal, est_oui
from .cerveau import AucunCerveau, creer_selecteur
from .commun import Masqueur, ecrire, horodatage, lire
from .config import MODELES
from .entrainement import entrainer
from .journal import Journal
from .memoire import Memoire
from .outils import Contexte, QuestionPourAurum, Registre
from .routines import EXEMPLE, Routines
from .validation import Validations

SUITE_EMAILS = 600  # secondes pendant lesquelles on peut rebondir sur des e-mails lus


def _est_un_travail(c) -> bool:
    """Un message d'Anthony à traiter avec la méthode complète."""
    return c.champs.get("mode", "").lower().replace("â", "a") == "tache"


class Shadow:
    def __init__(self, config, cerveaux=None, outils=None):
        self.config = config
        self.masquer = Masqueur(config.secrets())
        d = config.dossier
        self.journal = Journal(d / "journal", self.masquer)
        self.memoire = Memoire(d / "memoire", self.masquer)
        self.canal = Canal(config.partage, self.masquer)
        self.validations = Validations(d / "validations", self.journal, self._annoncer_demande)
        self.registre = Registre(config, self.journal, self.memoire, self.validations, outils)
        self.cerveaux = cerveaux or creer_selecteur(config, self.journal, self.masquer)
        self.agent = Agent(config, self.cerveaux, self.memoire, self.journal, self.registre, self.en_pause,
                           self._repondre_entre_deux)
        self.routines = Routines(d)
        self.fichier_pause = d / "pause"
        self.fichier_conversation = d / "conversation.jsonl"
        self.dossier_questions = d / "questions"
        self._liens = set()
        self._verrou = threading.Lock()
        self._reprise = 0.0
        self._attente = 60
        self._occupe = False
        self._sert_reception = False  # True dans le seul processus qui traite reception/
        self._en_aparte = False
        self.preparer()

    def preparer(self) -> None:
        """Crée le dossier maison s'il manque, sans jamais écraser un fichier existant."""
        self.config.dossier.mkdir(parents=True, exist_ok=True)
        for nom in ("personnalite.md", "regles.md"):
            if not (self.config.dossier / nom).exists():
                shutil.copyfile(MODELES / nom, self.config.dossier / nom)
        if not self.routines.fichier.exists():
            ecrire(self.routines.fichier, EXEMPLE)
        self.memoire.dossier.mkdir(exist_ok=True)
        self.canal.preparer()

    def contexte(self, **options) -> Contexte:
        return Contexte(self.config, self.journal, self.memoire, **options)

    # --- Pause ---

    def en_pause(self) -> bool:
        return self.fichier_pause.exists()

    def mettre_en_pause(self, pause: bool, par: str = "Anthony") -> None:
        if pause == self.en_pause():
            return
        if pause:
            ecrire(self.fichier_pause, horodatage() + "\n")
        else:
            self.fichier_pause.unlink(missing_ok=True)
            self._reprise = 0
        self.journal.noter("pause", f"{'mis en pause' if pause else 'relancé'} par {par}")
        self._etat_repos()

    # --- Conversation avec Anthony ---

    def dire(self, qui: str, texte: str, **marques) -> None:
        entree = {"qui": qui, "texte": self.masquer(texte), "date": horodatage(), "t": time.time(), **marques}
        with self._verrou, open(self.fichier_conversation, "a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
        self.journal.noter(qui, "(contient des e-mails, non recopié)" if marques.get("prive") else texte)

    def conversation(self, nombre: int = 60) -> list[dict]:
        if not self.fichier_conversation.exists():
            return []
        entrees = []
        with open(self.fichier_conversation, encoding="utf-8", errors="replace") as f:
            for ligne in collections.deque(f, maxlen=nombre):
                try:
                    entrees.append(json.loads(ligne))
                except ValueError:
                    continue
        return entrees

    def _historique(self, maxi: int = 0, sans_prive: bool = False) -> tuple[list[dict], bool]:
        """Les derniers échanges. Ceux qui citent des e-mails disparaissent après dix minutes."""
        maxi = maxi or self.config.max_historique
        entrees = self.conversation(30)
        suite = not sans_prive and any(e.get("emails_lus") and time.time() - e.get("t", 0) < SUITE_EMAILS for e in entrees)
        messages, taille = [], 0
        for e in reversed(entrees):
            if e.get("prive") and not suite:
                continue
            taille += len(e["texte"])
            if taille > maxi:
                break
            messages.insert(0, {"role": "user" if e["qui"] == "Anthony" else "assistant", "content": e["texte"]})
        while messages and messages[0]["role"] != "user":
            messages.pop(0)
        # Certains petits modèles exigent une alternance stricte : on fusionne les messages voisins.
        fusion = []
        for m in messages:
            if fusion and fusion[-1]["role"] == m["role"]:
                fusion[-1]["content"] += "\n\n" + m["content"]
            else:
                fusion.append(m)
        if fusion and fusion[-1]["role"] == "user":
            fusion.append({"role": "assistant", "content": "(pas encore répondu)"})
        return fusion, suite

    def discuter(self, texte: str, difficile: bool = False) -> str:
        texte = texte.strip()
        if not texte:
            return ""
        nom = f"anthony-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
        return self._discuter(nom, texte, difficile, "anthony")[0]

    def _discuter(self, nom, texte, difficile, origine, sans_prive=False) -> tuple[str, bool, bool]:
        """Mode tâche : la méthode complète. Renvoie (réponse, réussi, contient des e-mails)."""
        historique, prive = self._historique(sans_prive=sans_prive)
        self.dire("Anthony", texte, prive=prive)
        ctx = self.contexte(prive=prive, externe_lu=prive, liens=set(self._liens))
        reponse, reussi = self._essayer(lambda: self._executer(nom, texte, difficile, ctx, origine, historique))
        self.dire("Shadow", reponse, prive=ctx.prive, emails_lus=ctx.emails_lus)
        self._etat_repos()
        return self.masquer(reponse), reussi, ctx.prive

    def converser(self, texte: str, vocal: bool = False, nom: str = "discussion") -> tuple[str | None, bool, bool]:
        """Mode discussion : un seul passage dans le modèle, sans plan, sans outil, sans relecture.

        Même retour que _discuter ; la réponse est None si le message demande un vrai travail.
        """
        historique, prive = self._historique(self.config.max_historique_discussion, not self.config.pont_emails)
        ctx = self.contexte(prive=prive)
        self.canal.etat("en cours", nom, "je réfléchis", genre="discussion")
        reponse, reussi = self._essayer(lambda: self.agent.converser(texte, ctx, historique, vocal))
        if reponse is not None:
            self.dire("Anthony", texte, prive=prive)
            self.dire("Shadow", reponse, prive=prive)
        self._etat_repos()
        return reponse, reussi, prive

    def _essayer(self, travail) -> tuple[str | None, bool]:
        """Anthony attend une réponse : un échec se dit en français, il ne se tait pas."""
        try:
            if self.en_pause():
                raise EnPause
            return travail(), True
        except EnPause:
            return "Je suis en pause. Relance-moi quand tu veux.", False
        except AucunCerveau as e:
            return f"Je ne peux pas réfléchir pour l'instant, aucun cerveau ne répond ({e}).", False
        except Exception as e:
            self.journal.noter("panne", f"discussion : {type(e).__name__} {e}")
            return f"J'ai eu une panne ({type(e).__name__}). C'est noté dans mon journal.", False

    # --- Exécution commune (Anthony, Aurum, routines) ---

    def _executer(self, *args) -> str:
        self._occupe = True
        try:
            return self._executer_tache(*args)
        finally:
            self._occupe = False

    def _executer_tache(self, nom, texte, difficile, ctx, origine, historique=()) -> str:
        self.canal.etat("en cours", nom, "je commence")
        try:
            r = self.agent.traiter(
                texte, ctx, difficile, historique, suivi=lambda detail: self.canal.etat("en cours", nom, detail)
            )
        except QuestionPourAurum as q:
            question = self.masquer(str(q))
            if ctx.actions:
                texte += "\n\n[Déjà fait, à ne pas refaire : " + " ; ".join(ctx.actions) + "]"
            fiche = {"nom": nom, "texte": texte, "difficile": difficile, "origine": origine, "question": question}
            ecrire(self.dossier_questions / f"{nom}.json", json.dumps(fiche, ensure_ascii=False, indent=2))
            self.canal.deposer(nom, "question", question)
            self.journal.noter("question", f"posée à Aurum pour {nom}")
            return f"J'ai besoin de l'avis d'Aurum avant de continuer. Je lui ai demandé : {question}"
        if not ctx.prive:
            self._liens |= ctx.liens
            if len(self._liens) > 3000:
                self._liens.clear()
        if origine not in ("anthony", "discussion"):
            self.canal.deposer(nom, "compte-rendu", r.complet(), resultat="terminé", cerveau=r.cerveau)
        return r.complet()

    def _questions(self) -> list[dict]:
        fiches = []
        if self.dossier_questions.is_dir():
            for f in sorted(self.dossier_questions.glob("*.json")):
                try:
                    fiches.append(json.loads(lire(f)))
                except ValueError:
                    continue
        return fiches

    def _etat_repos(self) -> None:
        if self._occupe:  # une tâche tourne : son état « en cours » reste affiché
            return
        questions = self._questions()
        validations = self.validations.liste()
        autres = {"pause": self.en_pause(), "validations_en_attente": [v["id"] for v in validations]}
        if questions:
            detail = "j'attends la réponse d'Aurum : " + questions[0]["question"]
            self.canal.etat("bloqué", questions[0]["nom"], detail, **autres)
        else:
            self.canal.etat("terminé", "", "en pause" if autres["pause"] else "prêt", **autres)

    # --- Travail de fond : consignes d'Aurum et routines ---

    def travailler_une_fois(self) -> bool:
        """Traite une consigne ou une routine. Renvoie True si quelque chose a été fait."""
        self._sert_reception = True
        if self.en_pause():
            return False
        consignes = self.canal.consignes()
        # Anthony attend devant son téléphone : ses messages passent avant le travail de fond.
        message = min((c for c in consignes if c.type == "discussion"), key=_est_un_travail, default=None)
        if message:
            self._traiter_discussion(message)
            return True
        if time.monotonic() < self._reprise:
            return False
        consigne = next(iter(consignes), None)
        if consigne:
            self._traiter_consigne(consigne)
            return True
        routine = next(iter(self.routines.a_faire()), None)
        if routine:
            self._traiter_routine(routine)
            return True
        return False

    # --- Discussion par fichiers (l'application « Parler à Shadow », par pont.py) ---

    def _traiter_discussion(self, c) -> None:
        travail = _est_un_travail(c)
        if not c.texte:
            reponse, reussi, prive = "Ton message est arrivé vide.", False, False
        elif travail:
            reponse, reussi, prive = self._discuter(
                c.nom, c.texte, c.difficile, "discussion", sans_prive=not self.config.pont_emails)
        else:
            reponse, reussi, prive = self.converser(c.texte, est_oui(c.champs.get("vocal", "")), c.nom)
            if reponse is None:
                # C'est un vrai travail : la consigne reste dans la boîte, en mode tâche.
                self.journal.noter("discussion", f"{c.nom} demande un vrai travail")
                ecrire(c.fichier, f"---\ntype: discussion\nmode: tache\n---\n{c.texte}\n")
                self.canal.deposer(c.nom, "accuse", "Ça, c'est un vrai travail : je m'y mets. "
                                   "Je te réponds ici dès que j'ai fini.")
                return
        if reussi:
            self._reprise = 0  # le cerveau répond : inutile de faire patienter les autres tâches
        self._rendre_reponse(c.nom, reponse, "tache" if travail else "discussion", reussi, prive)
        self.canal.archiver(c)

    def _rendre_reponse(self, nom, texte, genre, reussi=True, prive=False) -> None:
        self.canal.deposer(nom, "reponse", texte, mode=genre, resultat="terminé" if reussi else "échec",
                           prive="oui" if prive else "non")

    def _repondre_entre_deux(self) -> None:
        """Entre deux étapes d'une longue tâche, Shadow répond à Anthony s'il lui parle."""
        if not self._sert_reception or self._en_aparte:
            return
        self._en_aparte = True
        try:
            etat = None
            for _ in range(3):
                messages = [c for c in self.canal.consignes() if c.type == "discussion" and not _est_un_travail(c)]
                if not messages or self.en_pause():
                    break
                etat = etat or self.canal.lire_etat()
                self._traiter_discussion(messages[0])
            if etat:
                self.canal.etat("en cours", etat.get("tache", ""), etat.get("detail", ""))
        except Exception as e:  # un aparté raté ne doit pas faire tomber la tâche
            self.journal.noter("panne", f"aparté : {type(e).__name__} {e}")
        finally:
            self._en_aparte = False

    def _patienter(self, nom: str, erreur) -> None:
        """Aucun cerveau : la tâche reste en attente et on réessaie de moins en moins souvent."""
        self._reprise = time.monotonic() + self._attente
        self._attente = min(self._attente * 2, 900)
        self.canal.etat("bloqué", nom, f"aucun cerveau disponible, je réessaierai ({erreur})")

    def _traiter_consigne(self, c) -> None:
        self.journal.noter("consigne", f"{c.nom} (type {c.type}), reçue d'Aurum")
        ctx = self.contexte()
        try:
            if c.type == "validation":
                self._valider_par_fichier(c)
            elif c.type == "entrainement":
                self.canal.etat("en cours", c.nom, "entraînement")
                self.canal.deposer(c.nom, "resultats", entrainer(self, c.texte))
            elif c.type == "reponse":
                self._reprendre(c, ctx)
            elif c.type == "tache" and c.texte:
                self._executer(c.nom, c.texte, c.difficile, ctx, "aurum")
            else:
                self.canal.deposer(c.nom, "compte-rendu", f"Consigne vide ou type « {c.type} » inconnu.", resultat="échec")
        except (AucunCerveau, EnPause) as e:
            if not ctx.actions:
                # Rien n'a été fait : la consigne reste dans la boîte et sera reprise.
                if isinstance(e, AucunCerveau):
                    self._patienter(c.nom, e)
                else:
                    self._etat_repos()
                return
            # Une partie est déjà faite : recommencer la ferait deux fois.
            raison = str(e) or "mise en pause"
            self.canal.deposer(
                c.nom, "compte-rendu",
                f"Tâche interrompue ({raison}). Déjà fait : {', '.join(ctx.actions)}. "
                "Je ne recommence pas tout seul, pour ne pas le faire deux fois.", resultat="échec",
            )
        except Exception as e:
            self.journal.noter("panne", f"{c.nom} : {type(e).__name__} {e}")
            self.canal.deposer(c.nom, "compte-rendu", f"Panne pendant la tâche ({type(e).__name__}).", resultat="échec")
        self._attente = 60
        self.canal.archiver(c)
        self._etat_repos()

    def _reprendre(self, c, ctx) -> None:
        """Une réponse d'Aurum débloque la tâche qui l'attendait."""
        fiches = self._questions()
        voulu = c.champs.get("tache", "").removesuffix(".md").strip()
        fiche = next((f for f in fiches if f["nom"] == voulu), None)
        if fiche is None and not voulu and len(fiches) == 1:
            fiche = fiches[0]
        if fiche is None:
            attendues = ", ".join(f["nom"] for f in fiches) or "aucune"
            self.canal.deposer(
                c.nom, "compte-rendu", f"Je ne sais pas à quelle question répond ce fichier. En attente : {attendues}.",
                resultat="échec",
            )
            return
        texte = f"{fiche['texte']}\n\n[J'ai demandé à Aurum : {fiche['question']}\nRéponse d'Aurum : {c.texte}]"
        fichier = self.dossier_questions / f"{fiche['nom']}.json"
        contenu = lire(fichier)
        fichier.unlink()  # une nouvelle question éventuelle recréera la fiche
        try:
            reponse = self._executer(fiche["nom"], texte, fiche["difficile"], ctx, fiche["origine"])
        except Exception:
            if not ctx.actions:
                ecrire(fichier, contenu)
            raise
        if fiche["origine"] in ("anthony", "discussion", "routine"):
            self.dire("Shadow", reponse, prive=ctx.prive, emails_lus=ctx.emails_lus)
        if fiche["origine"] == "discussion":
            self._rendre_reponse(fiche["nom"], reponse, "tache", prive=ctx.prive)

    def _traiter_routine(self, texte: str) -> None:
        nom = f"routine-{time.strftime('%Y%m%d-%H%M')}"
        self.journal.noter("routine", texte)
        ctx = self.contexte()
        try:
            reponse = self._executer(nom, texte, False, ctx, "routine")
        except EnPause:
            self._etat_repos()
            return
        except AucunCerveau as e:
            if not ctx.actions:
                self._patienter(nom, e)
                return
            reponse = f"Routine interrompue, aucun cerveau disponible. Déjà fait : {', '.join(ctx.actions)}."
        except Exception as e:
            self.journal.noter("panne", f"{nom} : {type(e).__name__} {e}")
            reponse = f"La routine « {texte} » est tombée en panne ({type(e).__name__})."
        self._attente = 60
        self.routines.marquer(texte)
        self.dire("Shadow", reponse, prive=ctx.prive, emails_lus=ctx.emails_lus)
        self._etat_repos()

    # --- Validations ---

    def _annoncer_demande(self, d: dict) -> None:
        self.canal.deposer(
            f"validation-{d['id']}", "demande",
            f"Je demande l'autorisation d'utiliser l'outil « {d['outil']} » avec :\n\n"
            f"{json.dumps(d['arguments'], ensure_ascii=False, indent=2)}\n\n"
            f"Pour répondre, déposer dans reception/ un fichier contenant :\n\n"
            f"---\ntype: validation\nid: {d['id']}\ndecision: oui (ou non)\n---",
        )

    def _valider_par_fichier(self, c) -> None:
        identifiant = c.champs.get("id", "").lower()
        decision = c.champs.get("decision", "").strip().lower()
        if decision not in ("oui", "non"):
            message = "Décision illisible : écrire « decision: oui » ou « decision: non ». Rien n'a été fait."
        else:
            message = self.decider(identifiant, est_oui(decision), "Aurum")
        self.canal.deposer(c.nom, "compte-rendu", message)

    def decider(self, identifiant: str, accord: bool, par: str) -> str:
        if self.en_pause():
            return "Je suis en pause : relance-moi avant de valider."
        d = self.validations.decider(identifiant, accord, par)
        if d is None:
            return "Demande introuvable ou déjà traitée."
        if accord:
            resultat = self.registre.executer(d["outil"], d["arguments"], self.contexte(valide=True))
            message = f"Action « {d['outil']} » validée par {par}. Résultat : {resultat}"
        else:
            message = f"Action « {d['outil']} » refusée par {par}. Je ne la fais pas."
        self.dire("Shadow", message)
        self._etat_repos()
        return message
