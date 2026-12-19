# Offline SET backup and restore

The prototype drives SPE Menu Lab through key events and LCD frames. There is no serial connection. Use [Menu Lab 1.0.1](https://github.com/danweecc/SPE-dash/releases/tag/menu-lab-v1.0.1) with the matching firmware files. Earlier versions did not reload the two antenna tables correctly.

**Multi-bank backup can write virtual EEPROM.** Selecting a bank uses SAVE. On the 2K-FA, COMBINER can prevent access to INPUT 2. By default the engine raises `Unavailable` in that situation. Explicit `allow_unlock=True` permits temporarily switching COMBINER off. Keep a copy of the virtual image before experimenting. Failed operations may have already saved some pages.

## Setup and tests

Run from `tools/menu-settings` in this branch. Set the environment variable to the directory containing the extracted emulator's `emulator.py`. The tests require all 11 firmware profiles unless you specify build IDs. Run with assertions enabled.

~~~powershell
$env:SPE_LAB = 'D:\path\to\SPE-menu-lab'
$env:PYTHONUTF8 = '1'
python -m pip install -r "$env:SPE_LAB/requirements.txt"
python test_lab.py
python test_lab.py --random
python test_scopes.py
~~~

- `test_lab.py` replays the 66 requests recorded from commit `221c577`. The expected result is 57 accepted changes and 9 conflict refusals with zero EEPROM requests. Each case reopens the file and checks the original SET pages, including assignments, after restoration.
- `test_lab.py --random` regenerates requests from the same 66 seeds and the current libraries. The regenerated May 2021 1.5K library includes 22 assignment slots, changing the candidate list. For the supplied profiles this run accepts 58 and refuses 8. The two runs overlap.
- `test_scopes.py` tests occupied swaps, local bypass, distinct saved grids, rejection of an incomplete second scope, selector restoration, loss and recovery of ANT5/6, and 2K INPUT 2 with and without COMBINER. It checks the reloaded snapshots and the actual 160 m LCD rows.
- Append IDs to limit a run, for example `python test_scopes.py 3 7 10`. To rebuild one library run `python buildlib.py 3` in a disposable copy. It overwrites `lib/3.json`.

## Back up both sides and restore later

~~~python
import json
from pathlib import Path
from engine import Engine
from lab import LabDevice

build = 7
lib = json.loads(Path(f"lib/{build}.json").read_text(encoding="utf-8"))
image = Path("experiment.json")

def open_engine():
    return Engine(LabDevice(build, image), lib)

backup = open_engine().read_all()
with Path("backup.json").open("x", encoding="utf-8") as f:
    json.dump(backup, f, indent=2)

# After editing the virtual image, reopen it and restore the saved pages.
saved = json.loads(Path("backup.json").read_text(encoding="utf-8"))
print(open_engine().restore_all(saved))
~~~

For a 2K image locked by COMBINER pass `allow_unlock=True` to both calls if temporary changes are intended. The engine checks INPUT 2 before restoring the lock and reports this in `verified_before_lock`. A lab restart can reset a volatile input selection. The engine checks the input title on re-entry.

The snapshot's `scopes` keys are `A` and `B`, or `1` and `2` on the 2K. The page IDs inside each scope are the original library keys, even where the key contains BANK "A" or INPUT 1. Select the scope by the outer key. The engine checks the actual LCD title against the selected scope. Global settings appear in both copies and must agree. The 2K shares CONFIG, TUN and RX across inputs.

For a single scope, use `engine.read()`, `engine.apply({(page, stop): value})` and `engine.restore(snapshot)`. Use `engine.select_scope("B")` or `engine.select_scope("2")` to change sides explicitly. Single-scope operations cannot protect unobserved settings in the opposite bank. Prefer a full backup before editing.

## Planning and limits

The planner checks mutually exclusive modes, hidden RX targets, competing RX-only ports, duplicate assignments on each band, available ports and bypass eligibility. Use `NO` for empty, `1` for port 1 and `1b` for its local bypass. The editor clears moving ports in scratch memory, assigns their new positions, toggles bypass where necessary, checks all visible slots and saves once.

Full restore establishes CONFIG in both banks first, then shared preferences, TUN ANT, accessible RX ANT and finally both assignment grids. Policy saves can rewrite both grids. The engine re-reads the pages, stops on repeated differences and returns to the backed-up selector on success. See the [EEPROM study](https://github.com/danweecc/SPE-dash/tree/main/docs/eeprom-study).

Verification covers visible SET controls supported by the library. The engine derives tunable and receive indications from the policy pages. A displayed `r` can conceal an underlying bypass flag. Hidden values, skipped bands, active per-band slot preferences, tuning memories and byte-for-byte image identity cannot be certified. The single-scope reader includes CAT and system report text for reference. CAT programming, display adjustments, PORT rate and hardware operation are outside the restore API. The original 1K-FA is outside these firmware tests.
