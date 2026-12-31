# Plugins for SPE Dash

| Folder | What it is |
| --- | --- |
| `streamdeck/` | the plugin for Elgato's Stream Deck |
| `ulanzi/` | the plugin for Ulanzi Studio (D100H and other Ulanzi decks) |
| `shared/` | what both use: the connection to the SPE Dash app, the two keys, their pictures |
| `test/` | tests with stand-ins for the Stream Deck software, Ulanzi Studio and the app |

To install a plugin, download it from the [Releases](../../../releases/latest) page and follow the
manual: [Stream Deck keys](../docs/MANUAL.md#stream-deck-keys), [Ulanzi keys](../docs/MANUAL.md#ulanzi-keys).

To build both, with Node.js 24: `npm install`, `npm test`, `npm run pack`. The files to publish are
then in `dist/`.
