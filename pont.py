#!/usr/bin/env python3
"""Le pont entre l'application « Parler à Shadow » et Shadow, par le cahier commun (Firebase).

    python3 pont.py code       inventer un code d'accès
    python3 pont.py verifier   essayer la connexion, sans rien envoyer à Shadow
    python3 pont.py            faire tourner le pont

Le pont ne parle à Shadow que par le canal fichiers (partage/reception et partage/envoi). Il n'ouvre aucun
port : c'est toujours lui qui appelle Firebase. Si aucun Shadow ne travaille déjà, il le fait travailler aussi.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

from shadow.canal import analyser
from shadow.commun import Verrou, ecrire, lire
from shadow.config import EXTENSIONS_AVATAR, RACINE, Config
from shadow.service import Shadow

REGLAGES_WEB = RACINE / "docs" / "parler" / "firebase-config.js"  # les mêmes réglages publics que l'application
SEL, TOURS = b"shadow_chat/v1", 310_000  # à garder identiques dans docs/parler/code.js
CODE_MINIMAL = 10
TEXTE_MAXI = 12_000
AVATAR_MORCEAU, AVATAR_MAXI = 700_000, 7_000_000
ID = re.compile(r"[a-z0-9-]{8,40}")
PRIVE = ("Ma réponse contient des e-mails : je ne la fais pas sortir de la maison. "
         "Elle t'attend sur ma page, chez Aurum.")


# --- Le code d'accès ---

def normaliser(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def salon(code: str) -> str:
    """L'adresse du salon dans Firebase. On ne peut pas remonter de l'adresse au code."""
    code = normaliser(code)
    if len(code) < CODE_MINIMAL:
        raise ValueError(f"code trop court : {CODE_MINIMAL} lettres ou chiffres au minimum")
    return hashlib.pbkdf2_hmac("sha256", code.encode(), SEL, TOURS).hex()


def inventer_code() -> str:
    lettres = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sans I, L, O, 0 ni 1, qu'on confond
    return "-".join("".join(secrets.choice(lettres) for _ in range(4)) for _ in range(3))


# --- Le cahier commun ---

class ErreurCahier(Exception):
    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


def _valeur(v) -> dict:
    if isinstance(v, bool):
        return {"booleanValue": v}
    if isinstance(v, int):
        return {"integerValue": str(v)}
    return {"stringValue": str(v)}


def _champs(document: dict) -> dict:
    return {nom: next(iter(v.values()), None) for nom, v in document.get("fields", {}).items()}


class Cahier:
    """Le strict nécessaire de Firestore, par son API REST : rien à installer."""

    def __init__(self, adresse_salon: str, session: Path, reglages: Path = REGLAGES_WEB):
        texte = lire(reglages)
        self.cle, projet = (re.search(rf'{c}:\s*"([^"]+)"', texte)[1] for c in ("apiKey", "projectId"))
        # Émulateurs Firebase, pour les essais : mêmes variables que les outils officiels.
        auth, base = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST"), os.environ.get("FIRESTORE_EMULATOR_HOST")
        prefixe = f"http://{auth}/" if auth else "https://"
        self.url_compte = f"{prefixe}identitytoolkit.googleapis.com/v1/accounts:signUp?key={self.cle}"
        self.url_jeton = f"{prefixe}securetoken.googleapis.com/v1/token?key={self.cle}"
        self.url = (f"http://{base}" if base else "https://firestore.googleapis.com") + "/v1/"
        self.documents = f"projects/{projet}/databases/(default)/documents"
        self.salon = f"{self.documents}/shadow_chat/{adresse_salon}"
        self.session = session

    def _http(self, url, corps, **entetes):
        entetes = {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in entetes.items()}}
        formulaire = entetes["Content-Type"] != "application/json"
        donnees = (urllib.parse.urlencode(corps) if formulaire else json.dumps(corps)).encode()
        requete = urllib.request.Request(url, donnees, entetes)
        try:
            with urllib.request.urlopen(requete, timeout=20) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            e.read()
            raise ErreurCahier(f"erreur HTTP {e.code}", e.code) from None
        except (OSError, ValueError) as e:
            raise ErreurCahier(f"injoignable ({type(e).__name__})") from None

    def _jeton(self) -> str:
        """Connexion anonyme, gardée d'une fois sur l'autre, comme sur les téléphones."""
        try:
            s = json.loads(lire(self.session))
        except ValueError:
            s = {}
        if s.get("fin", 0) > time.time() + 60:
            return s["jeton"]
        r = None
        if s.get("relance"):
            try:
                r = self._http(self.url_jeton, {"grant_type": "refresh_token", "refresh_token": s["relance"]},
                               Content_Type="application/x-www-form-urlencoded")
            except ErreurCahier as e:
                if e.code not in (400, 401, 403):  # simple coupure : ne pas créer un compte de plus
                    raise
        if r:
            s = {"jeton": r["id_token"], "relance": r["refresh_token"], "fin": time.time() + int(r["expires_in"])}
        else:
            r = self._http(self.url_compte, {"returnSecureToken": True})
            s = {"jeton": r["idToken"], "relance": r["refreshToken"], "fin": time.time() + int(r["expiresIn"])}
        ecrire(self.session, json.dumps(s))  # fichier lisible par son seul propriétaire (mkstemp)
        return s["jeton"]

    def _appel(self, chemin, corps):
        return self._http(self.url + urllib.parse.quote(chemin, safe="/:()"), corps,
                          Authorization=f"Bearer {self._jeton()}")

    def en_attente(self) -> list[dict]:
        """Ce qu'Anthony a envoyé et que Shadow n'a pas encore reçu, dans l'ordre. Coûte une lecture si c'est vide."""
        filtre = {"fieldFilter": {"field": {"fieldPath": "statut"}, "op": "EQUAL", "value": _valeur("envoye")}}
        lignes = self._appel(f"{self.salon}:runQuery", {"structuredQuery": {
            "from": [{"collectionId": "messages"}], "where": filtre, "limit": 30}})
        trouves = [{"id": x["document"]["name"].rsplit("/", 1)[1], **_champs(x["document"])}
                   for x in lignes if "document" in x]
        return sorted(trouves, key=lambda m: _instant(m.get("horodatage")))

    def ecrire(self, *ecritures) -> None:
        self._appel(f"{self.documents}:commit", {"writes": list(ecritures)})

    # Une « écriture » décrit un changement ; plusieurs données à ecrire() passent toutes ensemble, ou aucune.

    def nouveau_message(self, identifiant, **champs) -> dict:
        return {**self.document(f"messages/{identifiant}", "horodatage", **champs), "currentDocument": {"exists": False}}

    def statut(self, identifiant, statut) -> dict:
        return {"update": {"name": f"{self.salon}/messages/{identifiant}", "fields": {"statut": _valeur(statut)}},
                "updateMask": {"fieldPaths": ["statut"]}, "currentDocument": {"exists": True}}

    def document(self, chemin, heure="", **champs) -> dict:
        d = {"update": {"name": f"{self.salon}/{chemin}",
                        "fields": {k: v if isinstance(v, dict) else _valeur(v) for k, v in champs.items()}}}
        if heure:
            d["updateTransforms"] = [{"fieldPath": heure, "setToServerValue": "REQUEST_TIME"}]
        return d


def _instant(horodatage) -> float:
    try:
        # « 2026-12-23T10:00:00.123456Z » : la partie après la seconde a une longueur variable.
        base, _, fraction = str(horodatage).rstrip("Z").partition(".")
        return datetime.fromisoformat(base + "+00:00").timestamp() + float(f"0.{fraction or 0}")
    except ValueError:
        return time.time()


# --- Le pont ---

class Pont:
    PRESENCE = 60  # secondes entre deux « je suis là » ; l'application dit « injoignable » après 150 s

    def __init__(self, shadow, cahier):
        self.shadow, self.cahier = shadow, cahier
        self.canal = shadow.canal
        self.publies = self.canal.dossier / "publies"
        self.du_travail = threading.Event()
        self._etat, self._etat_le = None, 0.0
        self._avatar = None
        self._actif_le = time.monotonic()

    # Application -> Shadow

    def relever(self) -> int:
        messages = self.cahier.en_attente()
        for m in messages:
            self._recevoir(m)
        if messages:
            self._actif_le = time.monotonic()
            self.du_travail.set()
        return len(messages)

    def _recevoir(self, m) -> None:
        identifiant, genre = m["id"], m.get("genre")
        texte = str(m.get("texte", "")).strip()
        if m.get("expediteur") != "anthony" or not ID.fullmatch(identifiant) or not texte:
            return self.cahier.ecrire(self.cahier.statut(identifiant, "erreur"))
        if genre in ("pause", "reprise"):
            self.shadow.mettre_en_pause(genre == "pause", "Anthony, depuis l'application")
            return self.cahier.ecrire(self.cahier.statut(identifiant, "repondu"))
        nom = f"app-{identifiant}"
        if not self._deja_recu(nom):
            # L'en-tête est écrit ici, jamais repris du message : un message ne peut pas se faire passer
            # pour une validation ou une réponse d'Aurum.
            entete = ["type: discussion", f"mode: {'tache' if genre == 'tache' else 'auto'}",
                      f"vocal: {'oui' if m.get('vocal') is True else 'non'}"]
            fichier = self.canal.reception / f"{nom}.md"
            ecrire(fichier, "---\n" + "\n".join(entete) + f"\n---\n{texte}\n")
            # Le fichier est complet : on le date de l'envoi, pour garder l'ordre et ne pas faire attendre Shadow.
            date = min(_instant(m.get("horodatage")), time.time() - self.canal.AGE_MINIMAL - 0.1)
            os.utime(fichier, (date, date))
        self.cahier.ecrire(self.cahier.statut(identifiant, "recu"))

    def _deja_recu(self, nom) -> bool:
        """Après une coupure au mauvais moment, un message ne doit pas être traité deux fois."""
        c = self.canal
        return any((d / f"{nom}.md").exists() for d in (c.reception, c.traites)) or any(c.envoi.glob(f"{nom}.*"))

    # Shadow -> application

    def publier_reponses(self) -> int:
        fichiers = [f for genre in ("accuse", "reponse") for f in self.canal.envoi.glob(f"app-*.{genre}*.md")]
        for f in sorted(fichiers, key=lambda f: f.stat().st_mtime_ns):
            self._publier(f)
        if fichiers:
            self._actif_le = time.monotonic()
        return len(fichiers)

    def _publier(self, fichier) -> None:
        brut = lire(fichier)
        r = analyser(fichier.stem, brut)
        identifiant = r.champs.get("tache", "").removeprefix("app-")
        if ID.fullmatch(identifiant):
            accuse = r.type == "accuse"
            texte = r.texte
            if r.champs.get("prive") == "oui" and not self.shadow.config.pont_emails:
                texte = PRIVE
            if len(texte) > TEXTE_MAXI:
                texte = texte[:TEXTE_MAXI] + "\n\n(… la suite est sur ma page, chez Aurum)"
            # Le même fichier donne toujours le même identifiant : publié deux fois, il n'apparaît qu'une.
            empreinte = hashlib.sha256(brut.encode()).hexdigest()[:10]
            message = self.cahier.nouveau_message(
                f"{identifiant}-{empreinte}", expediteur="shadow", texte=texte or "(réponse vide)", statut="publie",
                genre="accuse" if accuse else r.champs.get("mode", "discussion"), reponse_a=identifiant)
            statut = self.cahier.statut(
                identifiant, "recu" if accuse else "erreur" if r.champs.get("resultat") == "échec" else "repondu")
            try:
                self.cahier.ecrire(message, statut)
            except ErreurCahier as e:
                if e.code == 404:  # le message d'Anthony a été effacé entre-temps : la réponse part seule
                    self.cahier.ecrire(message)
                elif e.code != 409:  # 409 : déjà publié juste avant une coupure
                    raise
        self.publies.mkdir(parents=True, exist_ok=True)
        os.replace(fichier, self.publies / fichier.name)

    def etat(self) -> dict:
        e = self.canal.lire_etat()
        detail = str(e.get("detail", ""))
        if self.shadow.en_pause():
            etat, detail = "pause", ""
        elif e.get("etat") == "en cours":
            etat = "reflexion" if e.get("genre") == "discussion" else "travail"
        elif e.get("etat") == "bloqué":
            etat, detail = "bloque", re.sub(r"( :| \().*", "", detail)  # la question elle-même reste à la maison
        else:
            etat, detail = "repos", ""
        return {"etat": etat, "detail": detail[:300], "validations": len(self.shadow.validations.liste()),
                "avatar": self._avatar or ""}

    def publier_etat(self) -> None:
        e, depuis = self.etat(), time.monotonic() - self._etat_le
        change = self._etat is None or e != self._etat
        # Un simple changement de détail (« j'utilise l'outil… ») attend 3 s : chaque écriture compte dans le quota.
        presse = self._etat is None or e["etat"] != self._etat["etat"]
        if presse or (change and depuis >= 3) or depuis >= self.PRESENCE:
            self.cahier.ecrire(self.cahier.document("etat/shadow", "maj", **e))
            self._etat, self._etat_le = e, time.monotonic()

    def publier_avatar(self) -> None:
        """L'avatar n'est pas dans le dépôt public : il passe par le salon, en morceaux de moins de 1 Mo."""
        image = self.shadow.config.fichier_avatar()
        self._avatar = ""
        if image is None:
            return
        octets = image.read_bytes()
        if len(octets) > AVATAR_MAXI:
            print(f"Avatar trop lourd pour l'application ({len(octets) // 1_000_000} Mo, 7 au maximum) : ignoré.")
            return
        genre = EXTENSIONS_AVATAR[image.suffix.lower()]
        morceaux = [octets[i:i + AVATAR_MORCEAU] for i in range(0, len(octets), AVATAR_MORCEAU)]
        signature = f"{hashlib.sha256(octets).hexdigest()[:16]}-{len(morceaux)}"
        temoin = self.shadow.config.dossier / "pont-avatar"
        if lire(temoin).strip() != signature + self.cahier.salon[-8:]:
            for i, m in enumerate(morceaux):
                self.cahier.ecrire(self.cahier.document(
                    f"avatar/{i}", genre=genre, signature=signature,
                    donnees={"bytesValue": base64.b64encode(m).decode()}))
            ecrire(temoin, signature + self.cahier.salon[-8:])
        self._avatar = signature

    # La boucle

    def intervalle(self) -> float:
        """Vite pendant une conversation, lentement sinon : le quota gratuit sert aussi aux autres applications.

        Au repos : 8 640 lectures par jour sur 50 000 gratuites.
        """
        calme = time.monotonic() - self._actif_le
        return 1.5 if calme < 300 else 4 if calme < 900 else 10

    def boucle(self, arret: threading.Event) -> None:
        prochaine, echecs = 0.0, 0
        while not arret.is_set():
            try:
                if self._avatar is None:
                    self.publier_avatar()
                self.publier_reponses()
                self.publier_etat()
                if time.monotonic() >= prochaine:
                    if self.relever():
                        self.publier_etat()
                    prochaine = time.monotonic() + self.intervalle()
                if echecs:
                    print("Connexion rétablie.")
                echecs = 0
            except ErreurCahier as e:
                echecs += 1
                if echecs == 1:
                    print("Cahier commun :", expliquer(e))
                    self.shadow.journal.noter("pont", expliquer(e))
                arret.wait(min(2 ** echecs, 300 if e.code in (403, 429) else 60))
            except Exception as e:  # le pont ne doit jamais mourir en silence
                self.shadow.journal.noter("panne", f"pont : {type(e).__name__} {e}")
                print("Panne du pont :", type(e).__name__, e)
                arret.wait(10)
            arret.wait(0.3)

    def dire_absent(self) -> None:
        try:
            self.cahier.ecrire(self.cahier.document("etat/shadow", "maj", **{**self.etat(), "etat": "absent", "detail": ""}))
        except ErreurCahier:
            pass  # l'application le verra au bout de 150 s


def expliquer(e: ErreurCahier) -> str:
    return {
        403: "accès refusé. Les règles firebase/firestore.rules sont-elles publiées ?",
        429: "quota gratuit du jour épuisé, je réessaie plus tard",
    }.get(e.code, f"{e}, je réessaie")


def moteur(shadow, pont, arret) -> None:
    """Fait travailler Shadow, comme « python3 -m shadow travailler », mais réveillé dès qu'un message arrive."""
    while not arret.is_set():
        try:
            fait = shadow.travailler_une_fois()
        except Exception as e:
            shadow.journal.noter("panne", f"pont, travail : {type(e).__name__} {e}")
            fait = False
            arret.wait(5)
        if not fait:
            pont.du_travail.wait(3)
            pont.du_travail.clear()


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="pont.py", description="Relie l'application « Parler à Shadow » à Shadow.")
    p.add_argument("commande", nargs="?", choices=("tourner", "code", "verifier"), default="tourner")
    a = p.parse_args(argv)
    if a.commande == "code":
        print(f"SHADOW_CHAT_CODE={inventer_code()}\n\nÀ mettre dans .env, puis à taper une fois dans l'application.")
        return
    config = Config.depuis_env()
    if not config.chat_code:
        sys.exit("SHADOW_CHAT_CODE n'est pas réglé dans .env. « python3 pont.py code » en invente un.")
    try:
        cahier = Cahier(salon(config.chat_code), config.dossier / "pont-session.json")
    except ValueError as e:
        sys.exit(f"SHADOW_CHAT_CODE : {e}")
    if a.commande == "verifier":
        try:
            print("Tout va bien. Messages en attente :", len(cahier.en_attente()))
        except ErreurCahier as e:
            sys.exit(f"Problème : {expliquer(e)}")
        return

    shadow = Shadow(config)
    unique = Verrou(config.dossier / "pont.verrou")
    if not unique.prendre():
        sys.exit("Un pont tourne déjà.")
    pont, arret = Pont(shadow, cahier), threading.Event()
    travail = Verrou(config.dossier / "travail.verrou")
    if travail.prendre():
        shadow._etat_repos()  # efface un « en cours » laissé par un arrêt brutal
        threading.Thread(target=moteur, args=(shadow, pont, arret), daemon=True).start()
        print("Pont ouvert, et Shadow travaille ici. (Ctrl+C pour arrêter)")
    else:
        print("Pont ouvert. Shadow travaille déjà dans une autre fenêtre : je lui passe les messages. (Ctrl+C pour arrêter)")
    try:
        pont.boucle(arret)
    except KeyboardInterrupt:
        print()
    finally:
        arret.set()
        pont.dire_absent()


if __name__ == "__main__":
    main()
