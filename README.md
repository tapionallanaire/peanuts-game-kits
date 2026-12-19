# Game kits for Peanuts Native

The newest signed build kit (`.pnk`) of each game. A kit holds a game's settings, fixes and shader tables. It has no game files, and you need your own copy of the game.

## Get a kit

- **In the app:** open the game's page, then Build, More ways, **Download the latest kit**. Settings, App, Updates, **Game kits** looks for newer kits for all your games at once. This needs an app version that has these buttons.
- **By hand:** download the `.pnk` file from the game's folder in [kits](kits), then pick it in the app with **Use a kit file**.

The app uses a kit only when it is newer than the one the game has and its signature is right. The kit it replaces is kept, so you can go back.

## What is here

| path | what |
|---|---|
| `kits/<title ID>/<title ID>-<version>-<sha12>.pnk` | the game's kit, one per folder |
| `kits/<title ID>/notes.tsv` | what each version changed |
| `index.toml`, `index.sig` | the list the app reads, and its Ed25519 signature |
| `signing-key.pub` | the public key that checks the signatures |
| `scripts/publish.sh` | signs and publishes a new kit |
| `scripts/verify.sh` | checks every kit and the list |

The kits come from the game profiles of [Peanuts Native](https://github.com/igawa6/peanuts-native) and keep its license, GPL-3.0.
