"""Les cerveaux de Shadow et le choix automatique entre eux.

Tous parlent le format « chat/completions » d'OpenAI : le téléphone d'Anthony comme Gemini.
"""

import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


class ErreurCerveau(Exception):
    """Ce cerveau n'a pas pu répondre."""


class AucunCerveau(Exception):
    """Aucun cerveau n'a pu répondre."""


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    """Une redirection pourrait emporter la clé vers un autre serveur : on la refuse."""

    def redirect_request(self, *args, **kwargs):
        return None


class CerveauHTTP:
    def __init__(self, nom, url, modele="", cle="", delai=120.0, externe=False, direct=False):
        self.nom = nom
        self.modele = modele
        self.cle = cle
        self.delai = delai
        self.externe = externe  # True : les données sortent de la maison
        self.direct = direct  # True : réseau local, on vérifie vite s'il est joignable
        url = url.strip().rstrip("/").removesuffix("/chat/completions")
        if direct and url and not urllib.parse.urlsplit(url).path:
            url += "/v1"
        self.url = url
        gestionnaires = [_SansRedirection()]
        if direct:
            gestionnaires.append(urllib.request.ProxyHandler({}))
        self._ouvreur = urllib.request.build_opener(*gestionnaires)

    def _appel(self, chemin, corps=None, delai=None):
        entetes = {"Content-Type": "application/json", "User-Agent": "agent-maison/1.0"}
        if self.cle:
            entetes["Authorization"] = f"Bearer {self.cle}"
        donnees = json.dumps(corps).encode() if corps is not None else None
        try:
            requete = urllib.request.Request(self.url + chemin, donnees, entetes)
            with self._ouvreur.open(requete, timeout=delai or self.delai) as r:
                return json.loads(r.read(20_000_000))
        except urllib.error.HTTPError as e:
            raise ErreurCerveau(f"erreur HTTP {e.code}") from None
        except (OSError, ValueError, UnicodeError) as e:
            raise ErreurCerveau(f"injoignable ou réponse illisible ({type(e).__name__})") from None
        except Exception as e:  # http.client.HTTPException, etc.
            raise ErreurCerveau(f"échec ({type(e).__name__})") from None

    def _verifier_joignable(self):
        """Un téléphone éteint se détecte en 3 secondes, sans attendre le long délai de réponse."""
        try:
            u = urllib.parse.urlsplit(self.url)
            port = u.port or (443 if u.scheme == "https" else 80)
            if u.scheme not in ("http", "https") or not u.hostname:
                raise ErreurCerveau("adresse mal écrite (attendu : http://adresse:port/v1)")
            socket.create_connection((u.hostname, port), timeout=3).close()
        except (OSError, ValueError, UnicodeError):
            raise ErreurCerveau("injoignable") from None

    def demander(self, messages, temperature=0.4) -> str:
        if self.direct:
            self._verifier_joignable()
        if not self.modele:
            try:
                self.modele = str(self._appel("/models", delai=10)["data"][0]["id"])
            except (KeyError, IndexError, TypeError):
                raise ErreurCerveau("aucun modèle annoncé : remplir PHONE_BRAIN_MODEL") from None
        corps = {"model": self.modele, "messages": messages, "temperature": temperature, "stream": False}
        reponse = self._appel("/chat/completions", corps)
        try:
            contenu = reponse["choices"][0]["message"]["content"]
            if isinstance(contenu, list):
                contenu = "".join(p.get("text", "") for p in contenu)
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ErreurCerveau("réponse mal formée") from None
        texte = nettoyer(contenu or "")
        if not texte:
            raise ErreurCerveau("réponse vide")
        return texte


def nettoyer(texte: str) -> str:
    """Retire le « raisonnement » que certains serveurs laissent dans la réponse."""
    texte = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", texte, flags=re.S)
    texte = re.sub(r"<\|channel>thought.*?<channel\|>", "", texte, flags=re.S)
    return texte.strip()


class Selecteur:
    """Le téléphone d'abord ; Gemini s'il est injoignable, s'il échoue, ou si la tâche est difficile."""

    PAUSE_APRES_ECHEC = 60  # secondes avant de réessayer un cerveau en panne

    def __init__(self, telephone=None, renforts=(), journal=None, masquer=None):
        self.telephone = telephone
        self.renforts = list(renforts)
        self.journal = journal
        self.masquer = masquer or str
        self.dernier = ""
        self._repos = {}

    def ordre(self, difficile=False, prive=False):
        tel = [self.telephone] if self.telephone else []
        cerveaux = self.renforts + tel if difficile else tel + self.renforts
        return [c for c in cerveaux if not (prive and c.externe)]

    def demander(self, messages, difficile=False, prive=False, temperature=0.4) -> str:
        """prive=True : le contenu (e-mails) ne doit pas quitter la maison."""
        cerveaux = self.ordre(difficile, prive)
        maintenant = time.monotonic()
        prets = [c for c in cerveaux if self._repos.get(id(c), 0) <= maintenant]
        raisons = []
        for c in prets or cerveaux:  # si tous sont au repos, on retente quand même
            envoi = [{"role": m["role"], "content": self.masquer(m["content"])} for m in messages]
            try:
                texte = c.demander(envoi, temperature=temperature)
            except ErreurCerveau as e:
                self._repos[id(c)] = time.monotonic() + self.PAUSE_APRES_ECHEC
                raisons.append(f"{c.nom} : {e}")
                self._noter(f"{c.nom} n'a pas répondu : {e}")
                continue
            self._repos.pop(id(c), None)
            if c.nom != self.dernier:
                self._noter(f"j'utilise {c.nom}")
            self.dernier = c.nom
            return texte
        if not raisons:
            raisons = [
                "e-mails réservés au téléphone, qui n'est pas réglé" if prive and self.renforts
                else "ni PHONE_BRAIN_URL ni GEMINI_API_KEY n'est réglé"
            ]
        raise AucunCerveau(" ; ".join(raisons))

    def _noter(self, texte):
        if self.journal:
            self.journal.noter("cerveau", texte)


def creer_selecteur(config, journal=None, masquer=None) -> Selecteur:
    telephone = None
    if config.phone_url:
        telephone = CerveauHTTP(
            "téléphone", config.phone_url, config.phone_modele, config.phone_cle, config.phone_delai, direct=True
        )
    renforts = []
    if config.gemini_cle:
        renforts = [
            CerveauHTTP(f"Gemini ({m})", GEMINI_URL, m, config.gemini_cle, 120, externe=True)
            for m in config.gemini_modeles
        ]
    return Selecteur(telephone, renforts, journal, masquer)
