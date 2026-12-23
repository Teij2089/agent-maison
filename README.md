# Shadow, l'agent maison

Shadow est le troisième membre de l'équipe, avec Anthony et Aurum. Ce dépôt contient seulement son code : sa mémoire, son journal et son dossier maison restent sur la machine, dans `maison/` (exclu du dépôt).

Python 3.10 ou plus. Aucune dépendance à installer, aucun service payant.

## Démarrer

```bash
cp .env.exemple .env
```

Remplir au moins `PHONE_BRAIN_URL` ou `GEMINI_API_KEY` dans `.env`, puis :

```bash
python3 -m shadow web
```

La page est sur http://127.0.0.1:8765. Tant que cette commande tourne, Shadow traite aussi les consignes d'Aurum et les routines.

| Commande | Effet |
|---|---|
| `python3 -m shadow` | discuter dans le terminal |
| `python3 -m shadow parler` | discussion rapide, avec le temps de chaque réponse |
| `python3 pont.py` | relier l'application « Parler à Shadow » |
| `python3 -m shadow travailler` | consignes et routines, sans page web |
| `python3 -m shadow entrainer exercices.md` | mode entraînement |
| `python3 -m shadow etat` / `pause` / `reprendre` | état, pause, relance |
| `python3 -m shadow valider ID` / `refuser ID` | répondre à une demande |
| `python3 -m unittest` | lancer les tests |

## Parler à Shadow depuis le téléphone

L'application d'Anthony est dans [`docs/parler/`](docs/parler/README.md) : discussion, dictée, voix et mode appel. Elle passe par Firebase et `pont.py`, sans ouvrir la machine d'Aurum. Installation et limites : [`docs/parler/README.md`](docs/parler/README.md).

Shadow a deux façons de répondre :

- **Discussion** : un seul passage dans le modèle, sans plan, sans outil et sans relecture. Il garde sa personnalité, sa mémoire et le fil récent.
- **Tâche** : la méthode complète, inchangée. Si un message de discussion demande un vrai travail, Shadow le dit et passe en mode tâche.

La page locale et `python3 -m shadow discuter` restent en mode tâche.

## Le cerveau du téléphone

Shadow a besoin d'une API locale compatible OpenAI sur le téléphone. **Nous n'avons pas trouvé cette fonction dans Google AI Edge Gallery** : le modèle y tourne, mais aucune documentation trouvée n'indique que l'application l'ouvre aux autres programmes. [OlliteRT](https://github.com/NightMean/OlliteRT), application libre bâtie sur Edge Gallery, le fait et propose Gemma 4 E4B (12 Go de mémoire vive demandés). C'est un projet tiers, non testé ici avec Shadow.

1. Démarrer le serveur dans l'application.
2. Copier l'adresse affichée dans `PHONE_BRAIN_URL`, par exemple `http://192.168.1.20:8000/v1`.
3. Activer un jeton d'accès si possible, et le mettre dans `PHONE_BRAIN_KEY`.

Choix automatique : le téléphone d'abord. Gemini prend le relais si le téléphone est injoignable ou échoue, ou si la tâche est marquée « difficile ». Un cerveau en panne est réessayé après une minute.

## Gemini gratuit

- La clé doit venir d'un projet Google **sans facturation activée**, sinon les appels peuvent être payants.
- Les quotas gratuits sont faibles et changent. Une tâche demande au moins 3 appels. `GEMINI_MODELS` donne les modèles à essayer dans l'ordre.
- En gratuit, Google peut utiliser ce qu'on lui envoie. Quand Gemini répond, il reçoit la mémoire utile, la fin du journal et la discussion récente. Le contenu des e-mails, lui, n'est jamais envoyé, sauf avec `SHADOW_GEMINI_EMAILS=oui`.

## Les fichiers de `maison/`

| Fichier | Rôle |
|---|---|
| `personnalite.md` | les traits de Shadow, à compléter par Aurum |
| `regles.md` | les règles qu'il suit |
| `memoire/*.md` | faits durables, un par ligne, modifiables à la main |
| `journal/AAAA-MM-JJ.md` | chaque action, horodatée |
| `routines.md` | routines : `- 07:30 \| tous \| Fais le point du matin` |
| `avatar.gif` (ou webp, png, svg…) | l'avatar ; ou indiquer un autre fichier avec `SHADOW_AVATAR` |
| `listes/`, `brouillons/` | listes et brouillons |
| `partage/` | le canal avec Aurum (déplaçable avec `SHADOW_PARTAGE`) |

## Pour Aurum : le canal

Déposer un fichier `.md` ou `.txt` dans `partage/reception/`. Le texte seul suffit pour une tâche. L'en-tête est facultatif :

```
---
type: tache
difficile: oui
---
Résume ce texte : …
```

| `type` | Autres champs | Effet |
|---|---|---|
| `tache` (par défaut) | `difficile: oui` | rend `envoi/<nom>.compte-rendu.md` |
| `discussion` | `mode: tache`, `vocal: oui` | message d'Anthony (déposé par `pont.py`) ; rend `envoi/<nom>.reponse.md`, et `.accuse.md` s'il devient une tâche |
| `reponse` | `tache: <nom>` | répond à `envoi/<nom>.question.md` et relance la tâche |
| `validation` | `id: …`, `decision: oui` ou `non` | répond à `envoi/validation-<id>.demande.md` |
| `entrainement` | | le texte est le fichier d'exercices ; rend `envoi/<nom>.resultats.md` |

`partage/etat.json` donne `etat` (`en cours`, `terminé` ou `bloqué`), `tache`, `detail`, `pause` et `validations_en_attente`. Les consignes traitées vont dans `traites/`.

Toute personne qui peut écrire dans `reception/` parle avec l'autorité d'Aurum, validations comprises : ne partager ce dossier qu'avec Aurum.

### Exercices

Un exercice par titre `##`. Ajouter `[difficile]` au titre pour utiliser Gemini. Pendant l'entraînement, Shadow ne peut rien écrire dans sa vraie mémoire ni lire les e-mails.

## Ajouter un outil

Créer un fichier dans `shadow/outils/` avec une liste `OUTILS` ; il est trouvé tout seul. L'exemple est en haut de `shadow/outils/__init__.py`.

Chaque outil déclare son `effet` : `lecture`, `local` ou `externe`. Un outil `externe` (envoyer, publier, payer) attend toujours l'accord d'Aurum ou d'Anthony. C'est aussi la valeur par défaut, pour qu'un oubli bloque l'outil. Ce contrôle est dans le code : le modèle ne peut pas le contourner.

## E-mails

Remplir les réglages `SHADOW_IMAP_…` (pour Gmail : un mot de passe d'application). Lecture seule et brouillons locaux ; aucune fonction d'envoi n'existe.

## Limites connues

- Jamais essayé avec le vrai téléphone, une vraie clé Gemini, une vraie boîte mail ni la vraie recherche web : les tests utilisent de faux services.
- En mode tâche, chaque réponse demande plusieurs passages dans le modèle (plan, travail, vérification) : sur téléphone, compter de l'attente.
- En mode discussion, la réponse n'est pas relue : plus rapide, mais une erreur n'est pas rattrapée.
- La relecture est faite par le même modèle : elle réduit les erreurs, sans les supprimer.
- La pause agit entre deux étapes ; elle ne coupe pas une réflexion déjà lancée.
- La recherche lit la page publique de DuckDuckGo, qui peut la bloquer ; Wikipédia sert alors de secours.
- Le masquage des secrets reconnaît les clés réglées et les formes courantes, pas un code écrit sans étiquette.
- La page web n'est pas chiffrée. Pour l'ouvrir au Wi-Fi de la maison : `SHADOW_WEB_HOTE=0.0.0.0` et un `SHADOW_WEB_CODE`. Ne jamais l'exposer à Internet.
