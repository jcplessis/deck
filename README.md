# Deck

Un « stream deck » maison : le téléphone affiche des touches dans son navigateur, le PC Windows les exécute.
Pas d'appli à installer, pas de limite de touches, et une reconnexion automatique.

## Installation

Il faut Windows et [Python](https://www.python.org/downloads/) 3.9 ou plus récent (cocher « Add python.exe to PATH »). Aucune autre dépendance.

1. Télécharger ce dossier et double-cliquer sur `Lancer le deck.bat`.
2. Si le pare-feu Windows demande, autoriser les **réseaux privés**.
3. Scanner le QR code affiché, avec le téléphone sur le même Wi-Fi.
4. Dans le navigateur du téléphone : menu > « Ajouter à l'écran d'accueil ».

`Demarrage auto - activer.bat` lance le deck avec Windows, sans fenêtre. `Relancer le deck.bat` le redémarre.

## Personnaliser

Au premier lancement, `config.exemple.json` est copié en `config.json`. Modifier `config.json` : le téléphone se met à jour à l'enregistrement, sans relancer.

```json
{"id": "carte", "nom": "Carte", "icone": "carte.svg", "clavier": ["m"]}
```

| Champ | Effet |
| --- | --- |
| `clavier` | Touches à enfoncer ensemble, par exemple `["ctrl", "c"]` (noms dans `VK`, au début de `server.py`) |
| `ouvrir` | Appli, fichier ou adresse : `"steam://rungameid/220200"` ou `["%LOCALAPPDATA%\\appli.exe", "argument"]` |
| `maintien: true` | La touche reste enfoncée tant que le doigt est posé |
| `repetition: true` | L'action se répète tant que le doigt est posé |
| `securite: 500` | Il faut appuyer ce temps-là, en millisecondes |
| `duree_ms: 1500` | Durée de l'appui envoyé au PC |

Chaque touche a `clavier` ou `ouvrir`, pas les deux. Les images vont dans `icones/` (SVG ou PNG carré).
Un profil qui a une liste `applis` s'affiche tout seul quand l'une d'elles passe au premier plan.

Le profil KSP d'exemple suit les touches de Kerbal Space Program en **AZERTY**. En QWERTY, « Plein gaz » est `z` au lieu de `w`.

## Bon à savoir

- **Sécurité** : la liaison n'est pas chiffrée et le QR code donne accès aux touches. À utiliser seulement sur un réseau de confiance. Pour révoquer les accès, supprimer `cle.txt` et relancer.
- **Jeux lancés en administrateur** (Genshin Impact par exemple) : Windows y bloque les touches simulées. Seuls le son, la capture et l'affichage du bureau fonctionnent.
- **Écran du téléphone** : s'il s'éteint, allonger la mise en veille.

## Crédits

- QR code : [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator), licence MIT
- Logos Claude, Brave et Twitter : [Simple Icons](https://simpleicons.org). Les marques restent à leurs propriétaires.
- Déclic : freesound, horsthorstensen, via sound-theme-freedesktop, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), volume et fin retouchés
