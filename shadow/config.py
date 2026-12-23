"""Réglages de Shadow : tout vient des variables d'environnement (ou du fichier .env)."""

import os
from dataclasses import dataclass, field
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MODELES = Path(__file__).resolve().parent / "modeles"
EXTENSIONS_AVATAR = {
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".png": "image/png",
    ".apng": "image/apng",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
}


def charger_env(fichier: Path) -> None:
    """Lit un fichier .env simple, sans écraser les variables déjà définies."""
    if not fichier.is_file():
        return
    for ligne in fichier.read_text(encoding="utf-8-sig").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        cle = cle.strip().removeprefix("export ").strip()
        valeur = valeur.strip()
        if len(valeur) >= 2 and valeur[0] == valeur[-1] and valeur[0] in "\"'":
            valeur = valeur[1:-1]
        if valeur:
            os.environ.setdefault(cle, valeur)


@dataclass
class Config:
    dossier: Path
    partage: Path | None = None
    avatar: Path | None = None
    phone_url: str = ""
    phone_modele: str = ""
    phone_cle: str = field(default="", repr=False)
    phone_delai: float = 300
    gemini_cle: str = field(default="", repr=False)
    gemini_modeles: tuple[str, ...] = ("gemini-3.8-flash", "gemini-3.5-flash-lite")
    gemini_emails: bool = False
    web_hote: str = "127.0.0.1"
    web_port: int = 8765
    web_code: str = field(default="", repr=False)
    chat_code: str = field(default="", repr=False)
    pont_emails: bool = False
    imap_hote: str = ""
    imap_utilisateur: str = ""
    imap_mot_de_passe: str = field(default="", repr=False)
    # Tailles maximales (en caractères) de ce qui est donné au petit modèle.
    max_memoire: int = 6000
    max_journal: int = 1500
    max_historique: int = 5000
    max_resultat_outil: int = 6000
    max_etapes: int = 8
    # En discussion, on donne moins à relire au modèle : c'est ce qui rend la réponse rapide.
    max_memoire_discussion: int = 2500
    max_historique_discussion: int = 3000

    def __post_init__(self):
        self.dossier = Path(self.dossier).expanduser()
        self.partage = Path(self.partage or self.dossier / "partage").expanduser()

    @classmethod
    def depuis_env(cls) -> "Config":
        charger_env(RACINE / ".env")
        e = lambda nom, defaut="": os.environ.get(nom, "").strip() or defaut
        modeles = tuple(m.strip() for m in e("GEMINI_MODELS").split(",") if m.strip())
        return cls(
            dossier=Path(e("SHADOW_DOSSIER", str(RACINE / "maison"))),
            partage=Path(e("SHADOW_PARTAGE")) if e("SHADOW_PARTAGE") else None,
            avatar=Path(e("SHADOW_AVATAR")).expanduser() if e("SHADOW_AVATAR") else None,
            phone_url=e("PHONE_BRAIN_URL"),
            phone_modele=e("PHONE_BRAIN_MODEL"),
            phone_cle=e("PHONE_BRAIN_KEY"),
            phone_delai=float(e("PHONE_BRAIN_DELAI", "300")),
            gemini_cle=e("GEMINI_API_KEY"),
            gemini_modeles=modeles or cls.gemini_modeles,
            gemini_emails=e("SHADOW_GEMINI_EMAILS").lower() in ("oui", "1", "true"),
            web_hote=e("SHADOW_WEB_HOTE", "127.0.0.1"),
            web_port=int(e("SHADOW_WEB_PORT", "8765")),
            web_code=e("SHADOW_WEB_CODE"),
            chat_code=e("SHADOW_CHAT_CODE"),
            pont_emails=e("SHADOW_PONT_EMAILS").lower() in ("oui", "1", "true"),
            imap_hote=e("SHADOW_IMAP_HOTE"),
            imap_utilisateur=e("SHADOW_IMAP_UTILISATEUR"),
            imap_mot_de_passe=e("SHADOW_IMAP_MOT_DE_PASSE"),
        )

    def secrets(self) -> list[str]:
        return [s for s in (self.phone_cle, self.gemini_cle, self.web_code, self.chat_code, self.imap_mot_de_passe) if s]

    def fichier_avatar(self) -> Path | None:
        """L'image réglée par SHADOW_AVATAR, sinon « avatar.* » dans le dossier de données."""
        candidats = [self.avatar] if self.avatar else [self.dossier / f"avatar{x}" for x in EXTENSIONS_AVATAR]
        for c in candidats:
            if c.suffix.lower() in EXTENSIONS_AVATAR and c.is_file():
                return c
        return None
