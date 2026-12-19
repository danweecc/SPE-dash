# Menu crawler (offline)

Drives the SET/CAT menu code of firmware 09_11_21_B_V3 in the Unicorn emulator, with EEPROM writes intercepted. No serial port is opened. Needs `unicorn==2.1.4` and your own copy of the .pk2 in `SPE_PK2`.

- `keys.py PAGE...` : effect of every front-panel key on each page (CONFIG ANTENNA CAT MANUAL DISPLAY TEMP ALARMS TUNANT RXANT)
- `walk.py PAGE...` : cursor ring for RIGHT/LEFT and the SET value cycle at each position
- `bfs.py START KEYS LIMIT OUT.json` : breadth-first crawl, e.g. `bfs.py 17,16,16,17 15,16,17,12 3000 cat.json`

The emulator starts with empty settings, so labels differ from a real amp. Findings are written up in the project doc "Amp menu navigation map".
