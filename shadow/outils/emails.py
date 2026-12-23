"""E-mails : lecture seule et brouillons. Il n'existe volontairement aucune fonction d'envoi."""

import email
import email.policy
import imaplib
import time

from ..commun import ecrire, nom_sur, une_ligne
from . import ErreurOutil, Outil
from .internet import _Texte


def _branche(config):
    return bool(config.imap_hote and config.imap_utilisateur and config.imap_mot_de_passe)


def _corps(message) -> str:
    partie = message.get_body(preferencelist=("plain", "html"))
    if partie is None:
        return "(pas de texte)"
    try:
        texte = partie.get_content()
    except (LookupError, ValueError, KeyError):
        texte = (partie.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if partie.get_content_type() == "text/html":
        p = _Texte()
        p.feed(texte)
        texte = p.texte()
    return texte.strip()


def lire_emails(ctx, nombre=5, non_lus="oui"):
    c = ctx.config
    try:
        nombre = max(1, min(int(nombre), 20))
    except (TypeError, ValueError):
        raise ErreurOutil("« nombre » doit être un nombre") from None
    ctx.prive = ctx.emails_lus = ctx.externe_lu = True  # avant la lecture : protège aussi en cas de panne au milieu
    try:
        with imaplib.IMAP4_SSL(c.imap_hote, timeout=30) as boite:
            boite.login(c.imap_utilisateur, c.imap_mot_de_passe)
            boite.select("INBOX", readonly=True)  # rien n'est modifié, même pas « lu »
            critere = "ALL" if str(non_lus).lower() in ("non", "false", "0") else "UNSEEN"
            _, donnees = boite.uid("search", None, critere)
            textes = []
            for uid in reversed(donnees[0].split()[-nombre:]):
                _, reponse = boite.uid("fetch", uid, "(BODY.PEEK[])")
                if not reponse or not isinstance(reponse[0], tuple):
                    continue
                m = email.message_from_bytes(reponse[0][1], policy=email.policy.default)
                textes.append(
                    f"De : {une_ligne(m.get('From', '?'), 150)}\nDate : {une_ligne(m.get('Date', '?'), 60)}\n"
                    f"Sujet : {une_ligne(m.get('Subject', '(sans sujet)'), 200)}\n{_corps(m)[:1000]}"
                )
    except (imaplib.IMAP4.error, OSError) as e:
        raise ErreurOutil(f"boîte mail inaccessible ({type(e).__name__})") from None
    ctx.journal.noter("e-mail", f"{len(textes)} e-mail(s) lu(s)")
    return "\n\n===\n\n".join(textes) or "Aucun e-mail à montrer."


def brouillon_email(ctx, destinataire, sujet, texte):
    fichier = ctx.config.dossier / "brouillons" / f"{time.strftime('%Y%m%d-%H%M%S')}-{nom_sur(str(sujet))}.md"
    ecrire(fichier, f"# Brouillon d'e-mail (NON ENVOYÉ)\n\nÀ : {une_ligne(destinataire)}\nSujet : {une_ligne(sujet)}\n\n{texte}\n")
    return f"Brouillon enregistré dans {fichier}. Il n'est PAS envoyé."


OUTILS = [
    Outil("lire_emails", "Lit les derniers e-mails d'Anthony, sans rien modifier.", lire_emails,
          {"nombre": "combien (5 par défaut, 20 maximum)", "non_lus": "oui ou non"},
          facultatifs=("nombre", "non_lus"), effet="lecture", prive=True, disponible=_branche),
    Outil("brouillon_email", "Prépare un brouillon d'e-mail, sans l'envoyer.", brouillon_email,
          {"destinataire": "à qui", "sujet": "le sujet", "texte": "le message"}, effet="local"),
]
