"""La page web locale d'Anthony : discuter, voir l'état et le journal, valider, mettre en pause."""

import base64
import hmac
import json
import queue
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .commun import Verrou
from .config import EXTENSIONS_AVATAR

PAGE = Path(__file__).with_name("page.html")
MAX_CORPS = 100_000
LOCAUX = ("127.0.0.1", "localhost", "::1")


class Ouvrier(threading.Thread):
    """Un seul fil fait réfléchir Shadow : les messages d'Anthony passent avant le travail de fond."""

    def __init__(self, shadow):
        super().__init__(daemon=True)
        self.shadow = shadow
        self.messages = queue.Queue()
        self.occupe = False
        self.verrou = Verrou(shadow.config.dossier / "travail.verrou")
        self.fond = self.verrou.prendre()
        if self.fond:
            shadow._etat_repos()  # efface un « en cours » laissé par un arrêt brutal

    def run(self):
        while True:
            try:
                texte, difficile = self.messages.get(timeout=3)
            except queue.Empty:
                texte = None
            try:
                if texte is not None:
                    self.occupe = True
                    self.shadow.discuter(texte, difficile)
                elif self.fond:
                    self.shadow.travailler_une_fois()
            except Exception as e:  # l'ouvrier ne doit jamais mourir
                self.shadow.journal.noter("panne", f"ouvrier : {type(e).__name__} {e}")
                time.sleep(5)
            finally:
                self.occupe = False


def creer_serveur(shadow, ouvrier=None) -> ThreadingHTTPServer:
    c = shadow.config
    if c.web_hote not in LOCAUX and len(c.web_code) < 12:
        raise SystemExit("Pour ouvrir la page au réseau, choisir un SHADOW_WEB_CODE d'au moins 12 caractères.")
    jeton = secrets.token_urlsafe(24)
    ouvrier = ouvrier or Ouvrier(shadow)

    class Guichet(BaseHTTPRequestHandler):
        server_version = "Shadow"
        sys_version = ""
        timeout = 30

        def log_message(self, *args):
            pass

        def _repondre(self, code, corps, genre="application/json; charset=utf-8", csp="default-src 'none'", **entetes):
            if not isinstance(corps, bytes):
                corps = json.dumps(corps, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", genre)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", csp + "; frame-ancestors 'none'")
            for nom, valeur in entetes.items():
                self.send_header(nom.replace("_", "-"), valeur)
            self.end_headers()
            self.wfile.write(corps)

        def _autorise(self, api) -> bool:
            if c.web_code:
                recu = ""
                try:
                    genre, _, b64 = self.headers.get("Authorization", "").partition(" ")
                    if genre.lower() == "basic":
                        recu = base64.b64decode(b64).decode().partition(":")[2]
                except ValueError:
                    pass
                if not hmac.compare_digest(recu.encode(), c.web_code.encode()):
                    if recu:
                        time.sleep(1)
                    self._repondre(401, {"erreur": "code demandé"}, WWW_Authenticate='Basic realm="Shadow", charset="UTF-8"')
                    return False
            else:
                # Un site malveillant ne doit pas pouvoir se faire passer pour cette page.
                hote = re.sub(r":\d+$", "", self.headers.get("Host", "")).strip("[]")
                if hote not in LOCAUX:
                    self._repondre(403, {"erreur": "hôte refusé"})
                    return False
            if api and not hmac.compare_digest(self.headers.get("X-Jeton", "").encode(), jeton.encode()):
                self._repondre(403, {"erreur": "page périmée, à recharger"})
                return False
            return True

        def do_GET(self):
            chemin = self.path.split("?")[0]
            if not self._autorise(chemin.startswith("/api/")):
                return
            if chemin == "/":
                nonce = secrets.token_urlsafe(16)
                page = PAGE.read_text(encoding="utf-8").replace("{{NONCE}}", nonce).replace("{{JETON}}", jeton)
                csp = (
                    f"default-src 'none'; img-src 'self'; connect-src 'self'; style-src 'nonce-{nonce}'; "
                    f"script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'"
                )
                self._repondre(200, page.encode(), "text/html; charset=utf-8", csp)
            elif chemin == "/avatar":
                image = c.fichier_avatar()
                if image is None:
                    return self._repondre(404, {"erreur": "pas d'avatar"})
                csp = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
                self._repondre(200, image.read_bytes(), EXTENSIONS_AVATAR[image.suffix.lower()], csp)
            elif chemin == "/api/etat":
                self._repondre(200, self._etat())
            else:
                self._repondre(404, {"erreur": "introuvable"})

        def _etat(self):
            image = c.fichier_avatar()
            return {
                "etat": shadow.canal.lire_etat(),
                "pause": shadow.en_pause(),
                "occupe": ouvrier.occupe or not ouvrier.messages.empty(),
                "cerveau": shadow.cerveaux.dernier,
                "avatar": f"/avatar?v={image.stat().st_mtime_ns}" if image else "",
                "conversation": [
                    {k: e.get(k, "") for k in ("qui", "texte", "date")} for e in shadow.conversation()
                ],
                "journal": shadow.journal.lire(maxi=12000),
                "validations": shadow.validations.liste(),
            }

        def do_POST(self):
            if not self._autorise(True):
                return
            try:
                taille = int(self.headers.get("Content-Length", "0"))
                if not 0 < taille <= MAX_CORPS:
                    raise ValueError
                corps = json.loads(self.rfile.read(taille))
                if not isinstance(corps, dict):
                    raise ValueError
            except ValueError:
                self.close_connection = True
                return self._repondre(400, {"erreur": "demande illisible ou trop longue"})
            if self.path == "/api/message":
                texte = str(corps.get("texte", "")).strip()
                if not texte:
                    return self._repondre(400, {"erreur": "message vide"})
                ouvrier.messages.put((texte, corps.get("difficile") is True))
                self._repondre(202, {"ok": True})
            elif self.path == "/api/pause":
                shadow.mettre_en_pause(corps.get("pause") is True)
                self._repondre(200, {"pause": shadow.en_pause()})
            elif self.path == "/api/validation":
                if not isinstance(corps.get("accord"), bool):
                    return self._repondre(400, {"erreur": "décision manquante"})
                message = shadow.decider(str(corps.get("id", "")), corps["accord"], "Anthony")
                self._repondre(200, {"message": message})
            else:
                self._repondre(404, {"erreur": "introuvable"})

    serveur = ThreadingHTTPServer((c.web_hote, c.web_port), Guichet)
    serveur.daemon_threads = True
    if not ouvrier.is_alive():
        ouvrier.start()
    return serveur
