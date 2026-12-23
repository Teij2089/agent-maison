# Parler à Shadow

La ligne directe entre Anthony et Shadow : écrire, dicter, écouter, appeler.

![La discussion, l'écoute, la réflexion et la réponse](apercu.webp)

Adresse, une fois GitHub Pages activé : **https://teij2089.github.io/agent-maison/parler/**
Pour voir l'application sans rien installer, ajouter `?demo` : un faux Shadow y récite des réponses prévues.

```
téléphone  <->  Firebase (shadow_chat)  <->  pont.py  <->  partage/reception et envoi  <->  Shadow
```

La machine d'Aurum n'accepte aucune connexion : c'est toujours `pont.py` qui appelle Firebase.

## Mise en service (une seule fois)

**1. Publier les règles Firebase.** [Console Firebase](https://console.firebase.google.com), projet `liste-courses-867a9`, Firestore Database, onglet Règles. Copier d'abord les règles en place dans un fichier de secours. Elles doivent être celles de `heure-morte/cendrebrume/firestore.rules` ; si elles contiennent autre chose, l'ajouter à [`firebase/firestore.rules`](../../firebase/firestore.rules) avant de continuer. Remplacer ensuite tout le texte par ce fichier, puis Publier.

**2. Activer GitHub Pages.** Dépôt `agent-maison`, Settings, Pages, « Deploy from a branch », branche `main`, dossier `/docs`.

**3. Chez Aurum**, inventer un code, le mettre dans `.env`, puis vérifier la connexion :

```bash
python3 pont.py code
```

```bash
python3 pont.py verifier
```

**4. Lancer le pont** et le laisser tourner :

```bash
python3 pont.py
```

Il fait aussi travailler Shadow (consignes, routines). Si `python3 -m shadow web` ou `travailler` tourne déjà, il se contente de passer les messages ; dans ce cas, relancer d'abord cette autre commande pour qu'elle prenne la nouvelle version.

**5. Sur le téléphone**, ouvrir l'adresse dans Chrome, taper le code, puis menu ⋮ et « Ajouter à l'écran d'accueil ». Un appui long sur l'icône propose « Appeler Shadow ».

## Ce que voit Anthony

| État | Signification |
|---|---|
| Au repos | prêt |
| Réfléchit | il répond à une discussion |
| Travaille | il applique sa méthode complète, avec l'étape en cours |
| En pause | les messages attendent la reprise |
| Bloqué | il attend Aurum, ou aucun cerveau ne répond |
| Injoignable | le pont ne donne plus signe de vie ; les messages attendent son retour |

**Confier une tâche** envoie directement en mode tâche. Sans ce bouton, Shadow décide lui-même. Il répond aussi aux messages de discussion entre deux étapes d'une longue tâche.

**L'avatar** : `maison/avatar.*` (ou `SHADOW_AVATAR`) est envoyé par le salon, jusqu'à 7 Mo, sans passer par le dépôt public. Sans image, Shadow est une éclipse dessinée par l'application.

## Sécurité

- Le code n'est ni dans le dépôt, ni dans Firebase, ni gardé par le téléphone : seule son empreinte (PBKDF2, 310 000 tours) sert d'adresse au salon.
- **Qui a le code peut lire la discussion et parler à la place d'Anthony.** En cas de doute, changer `SHADOW_CHAT_CODE` : un nouveau salon, vide, s'ouvre.
- Les messages ne sont pas chiffrés de bout en bout. Ils sont lisibles dans la console Firebase, comme les données des applications familiales.
- Un message de l'application ne peut jamais valider une action. Les validations restent sur la page de Shadow et dans le canal d'Aurum.
- Une réponse qui contient des e-mails n'est pas publiée, sauf avec `SHADOW_PONT_EMAILS=oui`.
- La dictée de Chrome envoie en général le son à Google pour le transcrire.

## Limites

- **La vitesse réelle n'est pas mesurée** : elle dépend de Gemma sur le téléphone. `python3 -m shadow parler` affiche le temps de chaque réponse.
- **La voix n'a été essayée qu'avec un faux micro et un faux haut-parleur.** Chrome sur Android peut émettre un bip à chaque ouverture du micro.
- L'appel demande un écran allumé et l'application au premier plan : Android coupe le micro sinon.
- Pas de notification quand Shadow répond alors que l'application est fermée.
- Au repos, le pont regarde toutes les 10 secondes : le premier message peut attendre d'autant, les suivants 1,5 seconde. C'est un choix pour le quota gratuit de Firebase (50 000 lectures par jour, partagées avec les applications familiales), dont il prend environ 9 000 au repos.
- Le tri entre discussion et tâche est fait par le petit modèle, qui peut se tromper : le bouton « Confier une tâche » tranche.

## Développer

| Fichier | Rôle |
|---|---|
| `app.js`, `index.html`, `style.css` | la page |
| `appel.js` | le déroulé d'un appel, sans affichage |
| `voix.js`, `texte.js` | dictée, lecture, mise en forme |
| `cahier.js`, `code.js` | Firebase, code d'accès |
| `eclipse.js` | le dessin de Shadow |
| `demo.js` | le faux Shadow de `?demo` |

Après une modification, changer `VERSION` dans `sw.js`.

Tests de la logique (Node 20 ou plus, rien à installer) :

```bash
node --test "tests/application/*.mjs"
```

Essai complet, avec les émulateurs Firebase, le vrai `pont.py` et un faux téléphone. Il faut Java et Playwright (`npm install --no-save playwright`). Dans une première fenêtre :

```bash
cd firebase && npx firebase-tools@14 emulators:start --only auth,firestore --project liste-courses-867a9
```

Dans une seconde :

```bash
node tests/bout_en_bout/essai.mjs
```
