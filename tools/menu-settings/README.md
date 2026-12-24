# Offline CAT and SET backup and restore

The prototype drives SPE Menu Lab through key events and LCD frames. There is no serial connection. Use [the matching Menu Lab](../menu-lab/README.md) with the matching firmware files. Earlier versions did not reload the two antenna tables correctly.

**Multi-bank backup can write virtual EEPROM.** Selecting a bank uses SAVE. On the 2K-FA, COMBINER can prevent access to INPUT 2. By default the engine raises `Unavailable` in that situation. Explicit `allow_unlock=True` permits temporarily switching COMBINER off. Keep a copy of the virtual image before experimenting. Failed operations may have already saved some pages.

## Firmware and backup scope

Use Menu Lab 1.3.0 for the [firmware and series audit](../menu-lab/FIRMWARE.md). The Python adapter accepts `LabDevice(build, path, series=1)` on supported builds. Use an independent EEPROM file for each simulated series. CAT, SET and combined snapshots record the firmware hash, series when known and band count. Restore refuses a mismatched profile before sending keys. Older snapshots lack that extra check.

CAT/SET snapshots exclude power tables and ATU memories. The Python lab adapter enables a guard on virtual EEPROM 0x8200–0x8247. A key that changes these unrelated settings is rolled back and raises an error. Earlier keys may already have saved data. Keep the original file. Raw Menu Lab deliberately leaves these side effects observable. This guard uses emulator visibility and does not run on a physical amplifier. Run `python test_profiles.py` to exercise it.

## Setup and tests

Run from `tools/menu-settings` in this branch. Set the environment variable to the directory containing the extracted emulator's `emulator.py`. The tests require all 25 firmware profiles for CAT and scope tests. The 66 recorded trials use the original 11 profiles unless you specify build IDs. Run with assertions enabled.

~~~powershell
$env:SPE_LAB = 'D:\path\to\SPE-menu-lab'
$env:PYTHONUTF8 = '1'
python -m pip install -r "$env:SPE_LAB/requirements.txt"
python test_lab.py
python test_lab.py --random
python test_scopes.py
python test_cat.py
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

## CAT backup and restore

The **CAT key** opens the two-column report. **SET → CAT** edits the active input. The report gives the interface, model and rate. For settings omitted there, the reader selects each relevant input, checks its title, opens the matching CI-V, CAT MODE or CAT CABLE preview, and leaves with DISPLAY. It restores the previous input. In the tested firmware profiles, standalone CAT reads issued zero virtual EEPROM write requests.

Using the `open_engine()` helper above, you can save and restore just CAT.

~~~python
cat = open_engine().read_cat()
with Path("cat.json").open("x", encoding="utf-8") as f:
    json.dump(cat, f, indent=2)

# Later, after changing the emulator settings
saved = json.loads(Path("cat.json").read_text(encoding="utf-8"))
result = open_engine().restore_cat(saved)
print(result["changed"], result["verified"])
~~~

`read_all()` includes this snapshot under `cat`. The full restore validates CAT and SET before editing, establishes CONFIG, restores CAT while both inputs are accessible, then restores SET preferences, policies and grids. It checks CAT again after the final selector changes. Older full backups without a `cat` key leave CAT alone. The existing single-scope `read()` and `restore()` remain SET-only, with report text for reference.

Example CAT snapshot for profile 7:

~~~json
{
  "model": "1.3K-FA",
  "firmware": "08_06_26_A_V3",
  "active_input": "1",
  "inputs": {
    "1": {"interface": "ICOM", "model": "ALL", "baud": 19200, "civ": "94h"},
    "2": {"interface": "YAESU", "model": "FT991/FTDX", "baud": 38400, "mode": "STANDARD (POLLING)"}
  }
}
~~~

Use the exact model label from the firmware. `engine.dev.cat_profile()` lists each profile's interfaces, models, rates and optional controls from the Menu Lab graph. The engine locates the actual choices by LCD highlight, verifies the input throughout the editor and checks both inputs after saving. Only changed inputs are programmed. A backup applies to the same model and firmware. It covers the active radio on each input, excluding inactive radio memories.

| Firmware profiles | ICOM editor | Other serial radios |
| --- | --- | --- |
| 0, 2 | 01h–AFh or DISABLED | No extra mode prompt |
| 1, 7, 8 | 01h–AFh or DISABLED | CAT MODE on KENWOOD, YAESU, TEN-TEC and ELECRAFT |
| 6, Taurus | 01h–BFh or DISABLED | CAT CABLE on those four interfaces |
| 3, 4, 5, 9, 10 | Goes straight to baud, omit `civ` | No extra mode prompt |

- The CI-V editor on profile 0 predates SPE's September 2022 two-way change. An editor does not establish cable capabilities. See [SPE's migration guidance as recorded in Menu Lab](https://github.com/danweecc/SPE-dash/blob/menu-lab-v1.0.1/tools/menu-lab/SPE-EEPROM.md#icom-and-the-21_09_22-change). The emulator cannot test actual CAT traffic.
- CI-V uses two uppercase hex digits followed by lowercase `h`, or `DISABLED`. The empty virtual image may read `00h`. It can be retained but cannot be selected again after a change. Restore rejects an unreachable `00h` before writing either input. SET on this page commits immediately, before baud confirmation. A failed restore may therefore already have saved a setting.
- Use `{"interface":"NONE"}` for no CAT. Some profiles commit immediately and others require confirmation. After confirming NONE, the lab reloads the saved image before verification because the Taurus simulator can show stale menu text on the first report. BAND DATA is a standalone interface on some profiles and the YAESU model `BAND-DATA` on others. Neither uses a baud field. On direct BAND DATA builds the report shows YAESU with empty TYPE and no rate.
- The 2K report remains readable when COMBINER blocks INPUT 2. For CAT-only restore, changing INPUT 2 under this lock requires `restore_cat(saved, allow_unlock=True)`. The engine checks both inputs before re-enabling COMBINER. INPUT 2 cannot remain selected with COMBINER on.
- `test_cat.py` exercises each recorded interface/model choice on each input, all eight rates across those choices, CI-V where supported, mode/cable changes, NONE and band data, invalid targets, standalone reloads, no-op restores and a combined CAT + SET restore. It uses persistent temporary images and checks readbacks after reopening.

## Planning and limits

The planner checks mutually exclusive modes, hidden RX targets, competing RX-only ports, duplicate assignments on each band, available ports and bypass eligibility. Use `NO` for empty, `1` for port 1 and `1b` for its local bypass. The editor clears moving ports in scratch memory, assigns their new positions, toggles bypass where necessary, checks all visible slots and saves once.

Full restore establishes CONFIG in both banks first, then CAT, shared preferences, TUN ANT, accessible RX ANT and finally both assignment grids. Policy saves can rewrite both grids. The engine re-reads the pages, stops on repeated differences and returns to the backed-up selector on success. See the [EEPROM study](https://github.com/danweecc/SPE-dash/tree/main/docs/eeprom-study).

Verification covers visible SET controls supported by the library. The engine derives tunable and receive indications from the policy pages. A displayed `r` can conceal an underlying bypass flag. Hidden values, skipped bands, active per-band slot preferences, tuning memories and byte-for-byte image identity cannot be certified. The single-scope reader includes CAT and system report text for reference. Display adjustments, PORT rate and hardware operation are outside the restore API. The original 1K-FA is outside these firmware tests.

## Rust port (spe-core)

`core/src/menu` is a port of `engine.py`, `planner.py` and `cat_settings.py`, used by the server and by the app's local mode. `export_libs.py` copies `lib/*.json` into `core/menu-libs/` with each build's CAT choices. `lab_bridge.py` lets the Rust tests drive Menu Lab:

~~~bash
SPE_LAB=/path/to/menu-lab cargo test --test menu_lab -- --nocapture   # from core/; MENU_LAB_BUILDS=0,4,9 limits builds
~~~

The Rust tests are the same as `test_lab.py`, `test_scopes.py` and `test_cat.py`. Without SPE_LAB they are skipped.
