"""Internet : chercher (DuckDuckGo, puis Wikipédia) et lire une page. Gratuit et sans clé."""

import http.client
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from . import ErreurOutil, Outil

AGENT = "Mozilla/5.0 (compatible; agent-maison/1.0)"
MAX_OCTETS = 3_000_000


def _publique(ip: str) -> bool:
    return ipaddress.ip_address(ip.split("%")[0]).is_global


def _connexion(adresse, *args, **kwargs):
    """Refuse les adresses de la maison (box, téléphone, ce PC), même cachées derrière un nom public."""
    s = socket.create_connection(adresse, *args, **kwargs)
    if not _publique(s.getpeername()[0]):
        s.close()
        raise ErreurOutil("cette adresse mène au réseau de la maison : refusé")
    return s


class _HTTP(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connexion


class _HTTPS(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _connexion


class _GereHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTP, req)


class _GereHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPS, req)


def telecharger(url: str) -> tuple[str, str]:
    """Renvoie (adresse finale, texte brut)."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ErreurOutil("seules les adresses http et https sont acceptées")
    # Sans proxy : c'est l'adresse réelle du site qui est contrôlée, redirections comprises.
    ouvreur = urllib.request.build_opener(urllib.request.ProxyHandler({}), _GereHTTP, _GereHTTPS)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "fr,en;q=0.5"})
        with ouvreur.open(req, timeout=25) as r:
            genre = r.headers.get_content_type()
            if not (genre.startswith("text/") or genre.endswith(("json", "xml"))):
                raise ErreurOutil(f"ce n'est pas une page de texte ({genre})")
            jeu = r.headers.get_content_charset() or "utf-8"
            brut = r.read(MAX_OCTETS)
            try:
                return r.url, brut.decode(jeu, "replace")
            except LookupError:
                return r.url, brut.decode("utf-8", "replace")
    except ErreurOutil:
        raise
    except urllib.error.HTTPError as e:
        raise ErreurOutil(f"le site a répondu par l'erreur {e.code}") from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise ErreurOutil(f"page injoignable ({type(e).__name__})") from None


class _Texte(HTMLParser):
    IGNORES = {"script", "style", "noscript", "svg", "template"}
    BLOCS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "section", "article", "title"}

    def __init__(self, base=""):
        super().__init__()
        self.base, self.morceaux, self.liens, self._saut = base, [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORES:
            self._saut += 1
        if tag in self.BLOCS:
            self.morceaux.append("\n")
        if tag == "a" and (h := dict(attrs).get("href")):
            try:
                self.liens.append(urllib.parse.urljoin(self.base, h))
            except ValueError:
                pass

    def handle_endtag(self, tag):
        if tag in self.IGNORES and self._saut:
            self._saut -= 1

    def handle_data(self, data):
        if not self._saut:
            self.morceaux.append(data)

    def texte(self):
        lignes = (" ".join(l.split()) for l in "".join(self.morceaux).splitlines())
        return "\n".join(l for l in lignes if l)


class _Resultats(HTMLParser):
    """Lit la page de résultats HTML de DuckDuckGo."""

    def __init__(self):
        super().__init__()
        self.resultats, self._champ = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "a" and "result__a" in classes:
            lien = a.get("href") or ""
            cible = urllib.parse.parse_qs(urllib.parse.urlsplit(lien).query).get("uddg")
            self.resultats.append({"titre": "", "lien": cible[0] if cible else lien, "extrait": ""})
            self._champ = "titre"
        elif "result__snippet" in classes and self.resultats:
            self._champ = "extrait"

    def handle_endtag(self, tag):
        if tag == "a":
            self._champ = None

    def handle_data(self, data):
        if self._champ:
            self.resultats[-1][self._champ] += data


def _duckduckgo(requete):
    _, page = telecharger("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": requete, "kl": "fr-fr"}))
    p = _Resultats()
    p.feed(page)
    # Les publicités repassent par duckduckgo.com : on les écarte.
    return [r for r in p.resultats if r["lien"].startswith("http") and "duckduckgo.com/y.js" not in r["lien"]]


def _wikipedia(requete):
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": requete, "format": "json", "srlimit": 5})
    _, brut = telecharger("https://fr.wikipedia.org/w/api.php?" + q)
    return [
        {
            "titre": r["title"] + " (Wikipédia)",
            "lien": "https://fr.wikipedia.org/wiki/" + urllib.parse.quote(r["title"].replace(" ", "_")),
            "extrait": re.sub(r"<[^>]+>", "", r["snippet"]),
        }
        for r in json.loads(brut)["query"]["search"]
    ]


def chercher_web(ctx, requete):
    requete = str(requete)[:300]
    if ctx.journal.masquer.contient_secret(requete):
        raise ErreurOutil("la recherche contient un secret : refusé")
    pannes = []
    for source in (_duckduckgo, _wikipedia):
        try:
            resultats = source(requete)[:6]
        except (ErreurOutil, ValueError, KeyError) as e:
            pannes.append(str(e))
            continue
        if resultats:
            ctx.externe_lu = True
            ctx.liens.update(r["lien"] for r in resultats)
            return "\n\n".join(
                f"{' '.join(r['titre'].split())}\n{r['lien']}\n{' '.join(r['extrait'].split())}" for r in resultats
            )
    if len(pannes) == 2:
        raise ErreurOutil("la recherche ne marche pas en ce moment (" + " ; ".join(pannes) + ")")
    return "Aucun résultat trouvé."


def lire_page(ctx, adresse):
    adresse = str(adresse).strip()
    # Le modèle ne peut pas fabriquer une adresse : sinon une page piégée pourrait lui faire
    # glisser des données de la famille dans un lien.
    if adresse not in ctx.liens:
        raise ErreurOutil("je n'ouvre que les adresses données par la personne ou trouvées par une recherche")
    finale, brut = telecharger(adresse)
    ctx.externe_lu = True
    p = _Texte(finale)
    p.feed(brut)
    ctx.liens.update(p.liens[:500])
    return f"Page {finale}\n\n{p.texte() or '(page sans texte lisible)'}"


OUTILS = [
    Outil("chercher_web", "Cherche des informations sur Internet.", chercher_web,
          {"requete": "les mots à chercher"}, effet="lecture", reseau=True),
    Outil("lire_page", "Lit le texte d'une page web déjà citée ou trouvée.", lire_page,
          {"adresse": "l'adresse complète"}, effet="lecture", reseau=True),
]
