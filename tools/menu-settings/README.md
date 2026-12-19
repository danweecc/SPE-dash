# Settings backup / restore / edit prototype (offline)

Python prototype that drives Daniel's SPE Menu Lab emulator like a real amp. Nothing here talks to a serial port.

- `buildlib.py <build>`: probes the lab and writes `lib/<build>.json` (pages, cursor stops, value cycles, scratch/live).
- `engine.py`: reader (full snapshot), planner/executor (`apply`), `restore` (diff, apply, re-read until it matches;
  hidden pages are reported as unverifiable; impossible combinations raise `Conflict`).
- `test_lab.py [builds]`: random change -> verify -> reload -> restore trials. Needs the lab at /home/user/lab2 (see lab.py).

Status 2026-12-19: no wrong results across the builds tested; impossible combinations are refused and restored.
Still to do (from Daniel's restore study): antenna suffixes, grid swaps, target check before writing, C->T->R->A order,
both banks and 2K INPUT 2.
