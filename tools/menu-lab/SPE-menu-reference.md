# SPE Expert · CAT and SET menu reference

This is an offline companion to SPE-menu-atlas.html. Choose the exact package in the atlas. Open a page to see the cursor, alternate examples, the result of each tested button and any calls observed at the emulated storage routine. The atlas and emulator have no connection to an amplifier. A path in the atlas describes one simulated starting state. Never replay it as a blind key sequence on live equipment.

## Leaving without changing the configuration

**OFF saves pending settings. DISPLAY is page-specific.** The BEEP edit survived DISPLAY and OFF in the virtual reload test. Never use OFF to discard edits. Even a repeated top-level EXIT requested 5 to 16 byte writes across the 38 profiles.

### What one DISPLAY event does

The companion SPE-DISPLAY-tests.csv contains 1,262 offline checks. Each starts with three CAT events and synthetic state. For a return to standby we compared two independent branches. One reopened the same page and compared the full character and highlight grid. The other issued OFF immediately and compared the resulting virtual EEPROM with a clean standby → OFF control. A cleared preview means the visible edit disappeared on reopening, no monitored edit or DISPLAY write occurred and the OFF images matched. These results apply to the stated edit only.

| Tested page or edit | DISPLAY result |
|---|---|
| SET ANTENNA, TUNABLE ANTENNAS, RX antenna | Cleared the first tested assignment or toggle on each build. No conclusion about destructive NO choices or tuning memories. |
| CI-V address | Cleared an unconfirmed 00h → 01h preview on all six editor builds. SET already writes before the baud page. |
| CAT MODE or CAT CABLE | Cleared the tested selector toggle where present. |
| OTHER SETTINGS bank B or 2018 STORAGE MANAGEMENT | Cleared the bank preview. |
| 2K OTHER SETTINGS remote antenna switch | Kept the toggle. OFF changed 00042 hex. |
| BEEP, START, temperature scale and TEMP/FANS fan management | Kept the edits. OFF changed 00001 hex. |
| 2K POWER-SUPPLY FAN | Cleared the QUIET preview. This differs from the smaller models' FAN MANAGEMENT. |
| DISPLAY SETTINGS | L− wrote 07FFF immediately. DISPLAY did not undo it. |
| Interface, model and rate selectors | Returned to standby after cursor movement. Moving focus alone cannot establish cancellation of settings. Check entry writes separately. |
| CAT NONE confirmation | Remained in the confirmation flow on builds with this prompt. |
| Tunable antenna port | Returned to its parent page. |
| Alarms and operating time | Stayed within the information pages in these tests. |
| Manual tune | No verified cancellation of a tuning edit. |

The CSV separates entry writes from edit and DISPLAY writes. A matching OFF image can conceal same-value requests. OFF is a diagnostic branch in the emulator only. The tests cover the default input and bank, with one event per key. Physical long holds, later background activity and the original 1K-FA are outside these results.

**Record first. Restore any pending edits before a required SAVE. Verify by reopening.** Several screens provide no visible Cancel. Some act on the highlighted item immediately.

1. Start in standby and receive. Record the exact model, release, active input and bank. Take a picture or preserve a complete frame of the untouched page. For CAT, record the report for both inputs before entering the editor.
2. Distinguish the cursor from a checkbox or value. Moving focus normally changes the choice acted on by SET. On CI-V and backlight pages the arrows can change the value itself. A preselected SAVE is easy to confirm unintentionally.
3. If only a SAVE path is available and you have made a change, restore **every** affected value, including linked fields and both slots of each antenna assignment. Compare against the original image before confirming. A radio change can alter which model, mode and baud pages follow. Restore the original interface first and its dependent choices in order.
4. If the original is unknown, the input or bank changed unexpectedly, or a field cannot be restored, stop. Do not guess, press SAVE to escape, or assume cycling power is harmless. Ask the operator to reconcile the displayed state.
5. A save of the original values can still perform storage writes. If the requirement is zero writes, do not enter a path whose only verified exit commits. For an observational inspection prefer the CAT report, stable SET overview and previously recorded captures. Separately check the values after leaving. An immediate readback establishes working state only.

### Physical DISPLAY and serial DISPLAY

The 1.3K and 1.5K Third Series manuals on p. 29 and the Taurus manual on p. 30 describe holding the physical DISPLAY key for more than one second to leave programming without applying edits. The 2K manual on p. 26 describes DISPLAY without specifying a duration. The original 1K has its own exit rules. Check the applicable edition. A serial key event has no demonstrated equivalence to a physical long press. A page may also intercept DISPLAY.

In the original eleven simulations we toggled BEEP from Off to On, issued a single DISPLAY event, then reopened SET. The screen showed On. Toggling twice before leaving restored Off. This records immediate RAM behaviour with peripherals stubbed. It does not contradict a long-press procedure or establish persistence after a real reboot. On the tested June 2026 1.3K, changing the CI-V address from 00h to 01h and using DISPLAY before SET returned to 00h on re-entry. Confirming the address with SET first called the storage routine and reopening after DISPLAY on the rate page showed 01h. A late exit cannot be assumed to undo an earlier confirmation.

## Reading the trees

The numbered build sections below list the options reached by moving forward from the emulator's initial highlight. An arrow means the result of SET on the named row. The tree can start on an existing choice, such as ICOM on a 2K that also offers SPE. Entries and their positions can move between releases. The same page title can lead to different rates, modes or choices. A model name alone is insufficient to select a path.

**Evidence.** Newer-model arrows come from isolated PIC32 application event handlers with synthetic RAM. EEPROM writes, LCD hardware and other peripheral calls are replaced by stubs. A nonzero call count is a warning about the tested transition. Zero means no call to that specific routine was observed in that event. Other writers, delayed work and hardware side effects are possible. The original 1K trees use the manuals and binary protocol specifications. They were not executed in 1K firmware.

## Button and page guide for the four newer families

| Page | Buttons and consequences | What to preserve or verify |
|---|---|---|
| Standby | CAT opens the two-input report. In the simulated cycle the next CAT shows system information and the third returns home. SET opens setup. INPUT at home changes input. | Use CAT for inspection. Record the model and actual release. |
| SETUP OPTIONS | Arrows select an item. SET opens it or changes the inline value. BEEP toggles keyboard feedback. START chooses standby or operate at power-up. On 2K, TEMP. changes the unit here. | Restore inline fields before EXIT. EXIT called the storage routine in every sample. |
| CONFIG / OTHER SETTINGS | SET selects the bank or changes the indicated switch, SO2R matrix or combiner option. Checkboxes show state. 2K has no bank choice here. | Record the complete set. Changes can interact. SAVE commits the group. The older 1.3K BANK page is called STORAGE MANAGEMENT. |
| ANTENNA | Arrows move by slot. SET cycles the assignment. Where shown, TUNE changes the ATU option. 2K uses three slots per band and input. Smaller units use two per band and bank. | Keep all slot values, suffixes and bypass states. SAVE is a commit. N/NO is a real assignment. Avoid trial changes. |
| SET → CAT | Arrows move over interfaces. SET advances, commits immediately, or leaves through the local EXIT. The direct CAT key is a different function. | Read both inputs first. A highlighted protocol is not proof of the saved protocol. Check the per-build tree before confirming anything. |
| SET CIV ADDRESS | Arrows change the address. INPUT disabled it on tested versions. SET saves and advances to rate selection. | Preserve disabled versus numeric address. SET can write before the final rate page. |
| Yaesu / Ten-Tec | Arrows select a model. SET takes the relevant branch. Yaesu BAND-DATA on older and 2K builds can commit directly. | Record exact displayed text. Later firmware may add or reorder radios. |
| CAT MODE / CAT CABLE TYPE | Arrows select the field or SAVE. SET on the field switches normal polling and passive Y mode, or Taurus standard and Y-cable. SAVE advanced to the rate page in the sampled paths. | Verify the actual label and value. Do not treat the two concepts as interchangeable. |
| CAT BAUD-RATE | Arrows move between available rates. SET confirms the highlighted rate and can begin storage immediately. | Record rate before moving. There is no separate SAVE row on these examples. Match the original rate and interface. |
| Confirm NONE | Where present, SET checks NO or YES. Move to SAVE and confirm. The initial NO path returned home with no calls observed. YES followed by SAVE invoked storage. DISPLAY showed no change in this dialog. | Read the warning. Other releases committed NONE directly. Never assume this confirmation exists. |
| MANUAL TUNE | L and C pairs adjust tuning. TUNE is a save function in the tuning context. SET returned home in the sampled idle state. | Do not exercise the RF or tuning controls during inspection. Dynamic RF measurements are outside the emulator. |
| DISPLAY SETTINGS | L−/L+ adjust light and C−/C+ adjust contrast. SET quits. The legend assigns INPUT to defaults. Some INPUT tests stalled on peripheral reads. On 2K the event called a writer. | Adjustment keys themselves can call a writer. Do not try defaults as a way back. Never substitute OPERATE for a menu key. |
| TEMP/FANS | SET on the selected field changes Fahrenheit/Celsius or Contest/Normal. Arrows move to SAVE. | Restore both values before confirming the group. |
| FAN NOISE on 2K | SET chooses Quiet or Normal. SAVE stores the choice. | Preserve the existing PSU fan policy. It differs from the smaller amplifiers’ fan setting. |
| ALARMS LOG / operating time | Arrows scroll where records exist. SET quits. DISPLAY can switch between the log and operating time on some older releases and 2K. | Avoid the clear-history combination. Empty examples do not test scrolling through populated logs. |
| TUN ANT | SET changes eligibility per connector. PORT opens the tunable antenna serial settings. SAVE stores the list. | Record all entries. Changing antenna type can affect tuning. |
| TUNABLE / TUNEABLE ANTENNAS PORT | Arrows select rate. SET stored a value in the sampled paths. DISPLAY from the default case returned to the antenna list. | This is the external antenna port, distinct from the radio CAT link. |
| RX ANT | SET changes RX Also / RX Only or Yes / No, depending on release. Some older screens start at ANT2. | Restore each listed port. Verify the correct bank and connected antenna configuration before SAVE. |
| STORING DATA | A transition screen. Previous headings and cursor attributes may remain visible. | Wait for completion. Do not press another key or assume the old menu is still active. |

## Original Expert 1K-FA

SPE groups Series I with the original guide and Series II and III with Rev 2.0. The 35-byte packet includes a context, flags and auxiliary bytes. The manual issue and serial protocol revision are separate. Use the packet discriminator when available. Early 80 hex and later A0/A1 hex records differ. First-series flags do not provide the later startup and temperature bits.

### Series I · original guide

- CAT information → two input summaries and firmware fields in context 03. The early protocol also defines an antenna/band report at 05.
- SET → ANTENNA, CAT, MANUAL TUNE, BACKLIGHT, CONTEST, BEEP, QUIT. SETUP OPTIONS is context 07. Use arrows to move and SET to act.
- ANTENNA → one assignment for each of ten bands on the selected input → SAVE. Preserve all entries. Its context is 08.
- CAT → SPE, ICOM, KENWOOD, YAESU, RS-232, NONE. Context 09 opens the interface selector. ICOM can lead to CI-V or band voltage. Yaesu can lead to a model or band data. Serial choices can lead to a rate. Restore the selected choice before confirming.
- MANUAL TUNE → L/C adjustments, TUNE saves, SET quits in the illustrated view. BACKLIGHT → slider. Treat final confirmation as a write. CONTEST and BEEP change inline. Restore them before QUIT.

### Series II and III · Rev 2.0 guide

- Hold physical CAT to see both input reports. The Rev 3.2 illustration shows release and press again for firmware information, then release to return. Both the report and release fields are present in context 03.
- SET → ANTENNA, CAT, MANUAL TUNE, BACKLIGHT, CONTEST, BEEP, START, TEMP., QUIT. The first three concern the selected input. The remaining preferences are global. The overview is context 06.
- SET ANTENNA → ten bands × two antenna slots per input, plus default slot → SAVE. Arrows move, SET cycles. The manual warns that NO can reset tuning memories. Putting the original label back may not recover lost memories.
- SET CAT → SPE, ICOM, KENWOOD, YAESU, TEN-TEC, FLEX-RADIO, RS-232, NONE. SET confirms a choice. Depending on the interface this can be the last step. The manual names Elecraft alongside Kenwood without depicting a separate Elecraft item.
  - SPE uses a fixed rate. ICOM → CI-V → rate, or voltage band without rate.
  - Kenwood → rate. Yaesu → model → rate except for BAND_DATA. Ten-Tec → model with a fixed rate. FlexRadio has no model choice in the illustrated path. RS-232 and NONE are distinct selections.
  - The guide lists 1200, 2400, 4800 and 9600. Confirming a rate returns to the main display. Recheck both inputs with CAT.
- MANUAL TUNE → L/C adjust, TUNE saves and SET quits. BACKLIGHT → arrow adjustment → SET saves. Record the original slider before moving it.
- CONTEST, BEEP, START and TEMP. → SET changes the highlighted value. Restore it before selecting QUIT and confirming with SET.

From standby, the later 1K manual (p. 46) shows DISPLAY opening alarm history, arrows scrolling the list and DISPLAY returning home. Avoid the clear-list combination.

The Series III manual contains a System Info illustration labelled Second Series. Its example release is not a guarantee about all Series III hardware. The Rev 2.0 guide repeats FT900 at Yaesu index 7. The manual picture on p. 54 shows FT990 at that position. Treat the latter as an inference until confirmed on the target release.

## Key-event replay by firmware package

Each row shows an observed result from a fresh branch of the simulation. Counts refer to calls, not physical bytes or fields. The first selected item can vary. Use the atlas for both inputs, the displayed options and cursor-level results.

### 1.3K-FA · 14_10_15_A_15s.pk2

Build 11 · 24 page groups · 585 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| CONFIG | STORAGE MANAGEMENT |
| EXIT | STORING DATA (6 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| EXIT | STANDBY |
| NONE | STORING DATA (100 writer calls) |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (100 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (24 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (100 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | STANDBY |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (54 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (54 writer calls) | STANDBY |
| STORAGE MANAGEMENT · SAVE · SET | STORING DATA (6 writer calls) | STANDBY |


### 1.3K-FA · 31_07_18_C_15s.pk2

Build 9 · 26 page groups · 591 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| BANK | STORAGE MANAGEMENT |
| EXIT | STORING DATA (8 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| EXIT | STANDBY |
| NONE | STORING DATA (120 writer calls) |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (120 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (24 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (120 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (56 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (56 writer calls) | STANDBY |
| STORAGE MANAGEMENT · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |


### 1.3K-FA · 30_09_20_D.pk2

Build 12 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.3K-FA · 02_12_20_C.pk2

Build 13 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.3K-FA · 09_03_21_A.pk2

Build 14 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.3K-FA · 09_11_21_B_V3.pk2

Build 0 · 29 page groups · 611 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | STORING DATA (111 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 09_11_21_C_V3.pk2

Build 15 · 29 page groups · 611 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | STORING DATA (111 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 21_09_22_A_V3.pk2

Build 16 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 19_09_23_A_V3.pk2

Build 17 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 26_07_24_A_V3.pk2

Build 18 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 22_10_24_A_V3.pk2

Build 19 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 15_04_26_A_V3.pk2

Build 1 · 32 page groups · 624 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | CAT MODE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | CAT MODE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → CAT MODE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → CAT MODE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| CAT MODE ON INPUT 1 · SAVE · SET | SET CAT BAUD-RATE ON INPUT 1 | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.3K-FA · 08_06_26_A_V3.pk2

Build 7 · 32 page groups · 624 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | CAT MODE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | CAT MODE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → CAT MODE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → CAT MODE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| CAT MODE ON INPUT 1 · SAVE · SET | SET CAT BAUD-RATE ON INPUT 1 | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA · 13_02_19_B.pk3

Build 37 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |
| NONE | STORING DATA (113 writer calls) |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 29_07_19_A.pk3

Build 20 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 17_04_20_A.pk3

Build 31 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 17_04_20_E.pk3

Build 29 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 30_09_20_D.pk3

Build 32 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 02_12_20_C.pk3

Build 33 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 09_04_21_B.pk3

Build 30 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (113 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (113 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (113 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 13_05_21_A.pk3

Build 3 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (109 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (109 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (109 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 01_07_21_A.pk3

Build 21 · 28 page groups · 607 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (14 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| NONE | STORING DATA (109 writer calls) |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (109 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (109 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (14 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (58 writer calls) | STANDBY |


### 1.5K-FA · 28_09_21_A_V3.pk3

Build 22 · 29 page groups · 611 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | STORING DATA (111 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA · 18_10_21_B_V3.pk3

Build 23 · 29 page groups · 611 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | STORING DATA (111 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA · 24_01_24_A_V3.pk3

Build 2 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA · 29_07_25_A_V3.pk3

Build 36 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA · 08_06_26_A_V3.pk3

Build 8 · 32 page groups · 624 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | CAT MODE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | CAT MODE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → CAT MODE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → CAT MODE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| CAT MODE ON INPUT 1 · SAVE · SET | SET CAT BAUD-RATE ON INPUT 1 | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA Taurus · 02_05_24_A_T.pk4

Build 28 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA Taurus · 28_03_25_A_T.pk4

Build 34 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA Taurus · 29_04_25_A_T.pk4

Build 35 · 30 page groups · 616 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → SET CAT BAUD-RATE ON INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1.5K-FA Taurus · 08_06_26_A_T.pk4

Build 6 · 32 page groups · 624 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | CAT CABLE TYPE INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | CAT CABLE TYPE INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → CAT CABLE TYPE INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → CAT CABLE TYPE INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| CAT CABLE TYPE INPUT 1 · SAVE · SET | SET CAT BAUD-RATE ON INPUT 1 | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 1K Taurus · 08_06_26_A_T.pk5

Build 25 · 32 page groups · 624 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA ON BANK "A" |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE ON BANK "A" |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP/FANS | TEMPERATURE AND FANS |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS ON BANK "A" |
| RX  ANT | RX-ALSO/RX-ONLY ANTENNA ON BANK "A" |
| EXIT | STORING DATA (16 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CIV ADDRESS ON INPUT 1 |
| KENWOOD | CAT CABLE TYPE INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | CAT CABLE TYPE INPUT 1 |
| BAND DATA | STORING DATA (111 writer calls) |
| NONE | Confirm NONE |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991/FTDX

- All entries → CAT CABLE TYPE INPUT 1

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → CAT CABLE TYPE INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTING REPORT · Page · CAT | System info (simulated calibration flag) | STANDBY |
| System info (simulated calibration flag) · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| SET ANTENNA ON BANK "A" · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CIV ADDRESS ON INPUT 1 · Page · SET | SET CAT BAUD-RATE ON INPUT 1 (1 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (111 writer calls) | STANDBY |
| CAT CABLE TYPE INPUT 1 · SAVE · SET | SET CAT BAUD-RATE ON INPUT 1 | STANDBY |
| Confirm NONE · NO [*] · SET | No visible change | No visible change |
| Confirm NONE · SAVE with YES checked · SET | STANDBY (111 writer calls) | — |
| Confirm NONE · SAVE · SET | STANDBY | No visible change |
| MANUAL TUNE ON BANK "A" · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| TEMPERATURE AND FANS · SAVE · SET | STORING DATA (16 writer calls) | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | No visible change |
| TUNABLE ANTENNAS ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS ON BANK "A" |
| RX-ALSO/RX-ONLY ANTENNA ON BANK "A" · SAVE · SET | STORING DATA (60 writer calls) | STANDBY |


### 2K-FA · 17_05_11_A.pk1

Build 24 · 23 page groups · 634 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNEABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (5 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| SPE | SET CAT BAUD-RATE ON INPUT 1 |
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (88 writer calls) |
| EXIT | STANDBY |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FT450/950, FT2000/9000, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FT450/950, FT2000/9000 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (88 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (20 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (88 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | STANDBY |
| TUNEABLE ANTENNAS · SAVE · SET | STORING DATA (45 writer calls) | STANDBY |
| TUNEABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNEABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (45 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (5 writer calls) | STANDBY |


### 2K-FA · 16_03_16_A_3s.pk1

Build 26 · 23 page groups · 646 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (5 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (94 writer calls) |
| EXIT | STANDBY |
| SPE | SET CAT BAUD-RATE ON INPUT 1 |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (94 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (94 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | STANDBY |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (49 writer calls) | STANDBY |
| TUNABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (49 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (5 writer calls) | STANDBY |


### 2K-FA · 11_10_17_C_3s.pk1

Build 27 · 24 page groups · 647 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (7 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (99 writer calls) |
| EXIT | STANDBY |
| SPE | SET CAT BAUD-RATE ON INPUT 1 |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (99 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (99 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (51 writer calls) | STANDBY |
| TUNABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (51 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (7 writer calls) | STANDBY |


### 2K-FA · 13_08_20_A.pk1

Build 10 · 25 page groups · 657 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (8 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (99 writer calls) |
| EXIT | STANDBY |
| SPE | SET CAT BAUD-RATE ON INPUT 1 |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (99 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (99 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| TUNABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |


### 2K-FA · 13_08_20_D.pk1

Build 4 · 25 page groups · 657 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (8 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (99 writer calls) |
| EXIT | STANDBY |
| SPE | SET CAT BAUD-RATE ON INPUT 1 |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (99 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (99 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| TUNABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |


### 2K-FA · 08_06_26_A.pk1

Build 5 · 25 page groups · 657 frame examples

| SETUP OPTIONS vs. INPUT 1 | SET on the highlighted entry |
|---|---|
| CONFIG | OTHER SETTINGS |
| ANTENNA | SET ANTENNA vs. INPUT 1 |
| CAT | SET CAT INTERFACE ON INPUT 1 |
| MANUAL TUNE | MANUAL TUNE |
| DISPLAY | DISPLAY SETTINGS |
| BEEP    Off | Same page · BEEP    On |
| START   Oprt | Same page · START   Stby |
| TEMP.   °F | Same page · TEMP.   °C |
| ALARMS LOG | ALARMS LOG |
| TUN ANT | TUNABLE ANTENNAS |
| RX  ANT | RX-ONLY ANTENNA |
| FAN NOISE | POWER-SUPPLY FAN |
| EXIT | STORING DATA (8 writer calls) |

| SET CAT INTERFACE ON INPUT 1 | SET on the highlighted entry |
|---|---|
| ICOM | SET CAT BAUD-RATE ON INPUT 1 |
| KENWOOD | SET CAT BAUD-RATE ON INPUT 1 |
| YAESU | SET YAESU MODEL ON INPUT 1 |
| TEN-TEC | SET TEN-TEC MODEL ON INPUT 1 |
| FLEX-RADIO | SET CAT BAUD-RATE ON INPUT 1 |
| ELECRAFT | SET CAT BAUD-RATE ON INPUT 1 |
| NONE | STORING DATA (99 writer calls) |
| EXIT | STANDBY |
| SPE | SET CAT BAUD-RATE ON INPUT 1 |

**YAESU** · FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991, BAND-DATA

- FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, FT1000 MP2, FT1000 MP3, FTxxxx 2007+, FT991 → SET CAT BAUD-RATE ON INPUT 1
- BAND-DATA → STORING DATA (99 writer calls)

**TEN-TEC** · OMNI VII, ORION I/II, JUPITER, ARGONAUT V

- All entries → SET CAT BAUD-RATE ON INPUT 1

| Local action | Result | DISPLAY from the same starting point |
|---|---|---|
| CAT SETTINGS REPORT · Page · CAT | SYSTEM INFO | STANDBY |
| SYSTEM INFO · Page · CAT | STANDBY | STANDBY |
| OTHER SETTINGS · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |
| SET ANTENNA vs. INPUT 1 · SAVE SETTINGS AND EXIT · SET | STORING DATA (22 writer calls) | STANDBY |
| SET CAT BAUD-RATE ON INPUT 1 · 1200 · SET | STORING DATA (99 writer calls) | STANDBY |
| MANUAL TUNE · Page · SET | STANDBY | STANDBY |
| DISPLAY SETTINGS · Page · SET | STANDBY | STANDBY |
| ALARMS LOG · Page · SET | STANDBY | Operating time |
| Operating time · Page · SET | STANDBY | ALARMS LOG |
| TUNABLE ANTENNAS · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| TUNABLE ANTENNAS PORT · 1200 · SET | STORING DATA (1 writer calls) | TUNABLE ANTENNAS |
| RX-ONLY ANTENNA · SAVE · SET | STORING DATA (52 writer calls) | STANDBY |
| POWER-SUPPLY FAN · SAVE · SET | STORING DATA (8 writer calls) | STANDBY |

## Sources and boundaries

- [SPE original 1K download index](https://www.spetlc.com/en/download-1kfa-2.html) · [Series I manual pp. 19–21](https://www.spetlc.com/images/download/1K-FA/serie1/EXPERT1K-FA-EN.pdf#page=19) · [Series II manual](https://www.spetlc.com/images/download/1K-FA/serie2/EXPERT1K-FA-EN-v2.0.pdf#page=48) · [Series III Rev 3.2 pp. 47–64](https://www.spetlc.com/images/download/1K-FA/serie3/EXPERT1K-FA-EN-rev.3.2.pdf#page=47)
- [Original programmer guide](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf) · [Rev 2.0 programmer guide](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf)
- [1.3K manual](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf#page=29) · [1.5K manual](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf#page=29) · [Taurus manual](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.2.pdf#page=30) · [2K manual](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=26)
- [Expert Amps USA LAN Box downloads](https://expertamps.com/products/SPE-LAN-Box-Downloard-Info-c204641758) and the 38 package labels identified by digest in SPE-firmware-index.csv. The local package archive is separate.

Examples cover reachable normal configuration pages in the tested profiles. They do not exhaust value permutations, option hardware, all 4 m or external switch variants, alarm contents, RF states, hidden service pages or live polling and persistence. The simulated system page can show invalid calibration, a different series or a zero serial as an artefact of synthetic RAM. Do not use this as a diagnosis. Some INPUT events on the display adjustment screen wait for unmodelled hardware. The original 1K examples are inferred and codes are revision-specific. No 1K firmware was available. No amplifier was connected.
