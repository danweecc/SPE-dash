# Manual match storage and automatic tuner stalls

## Manual SAVE replaces the automatic match

On all 25 profiles the manual page and automatic completion event 5 targeted the same three EEPROM addresses for the same selected record. There is no separate manual override flag in the record. The most recent successful save wins. The adjustment keys alone only change working settings. DISPLAY requested reload event 4 without committing the edits.

For example, suppose automatic tuning has stored a match and you adjust C on the manual page. The new C value is in use while editing. Leave with DISPLAY and the amplifier requests the previous stored match again. Use an accepted TUNE/SAVE instead and the edited value becomes the match recalled next time. A later automatic failure then requests that manual match. A later successful automatic tune can replace it. There is no separate saved copy of the earlier automatic result to switch back to.

The LCD label [TUNE]:SAVE applies on the manual page. A key press alone does not prove the firmware accepted the save. See the TX and SWR conditions below.

For the test slot, automatic completion requested bytes 23 56 41 in hexadecimal at 0x10400–0x10402. The L+, L−, C+, C−, L+, C+ sequence moved the working codes from L=35, C=342 to L=36, C=343 without a write. Manual TUNE/SAVE requested 24 57 41 at exactly those addresses. This compares real firmware writer calls in separate trials. It does not measure physical EEPROM retention.

The [frequency map](../../tools/menu-lab/atu-bands.csv) lists the available sub-band ranges. The record is selected by tuning sub-band and antenna, within the active bank on the smaller models or input on the 2K. For example the June 2026 1.3K V3 map assigns 13,991–14,049 kHz to selector 73 and 14,050–14,099 kHz to selector 74. Thus 14.020 and 14.040 MHz share one match in the same context. A fresh selection at 14.060 MHz uses another. With RF counter history from 14.020 MHz, 14.050 MHz still saves to 73 on this build. See [ATU hysteresis and save destinations](hold/README.md) for both directions and the older 2K exception. Boundaries can vary by firmware. A later automatic success can replace the manually saved match. Normal automatic failure requests reload, preserving the saved record.

In the manual page, 24 builds required TX indication for TUNE/SAVE. The 2011 2K (17_05_11_A.pk1) accepted RX and rejected TX. On 19 builds an additional antenna SWR check can refuse the save. The code compares against 352 or 502 hundredths according to hardware selection. The 2015 and 2018 1.3K and the three 2020/2026 2K images still wrote with a synthetic high reading. These are firmware acceptance tests, not safe operating limits. [Manual results](manual.csv) give writer counts, with the default lab hardware profile. The address comparison appears in same_as_auto.

## A route to a stalled search without forcing the bypass byte

This extends the [original search study](ATU-report.md). All 25 profiles reproduced a conditional stall using the firmware's own input-change and antenna-selection code. A single steady input with unchanged assignments did not reproduce it. Independent radio, hardware or controller interlocks could prevent the simulated sequence on a particular installation.

The direct stores to the bypass byte are concentrated in one antenna refresh routine per image. In June V3 event 3 reaches the call at 0x19A7C to 0xC428. It reads the selected antenna, its bypass bit and the antenna eligibility mask. An empty selection, bypassed assignment or missing eligibility bit can assert bypass. A separate receive antenna can temporarily request bypass in RX. The active-search guard on the stored L/C readers does not guard this bypass update. Ordinary INPUT, BAND± and ANT key events are suppressed during the active search. Hardware TX input reports take a different path.

The offline test started a search on input 1, observed C advance to 101, simulated ten missing measurement windows in RX and then a TX report for input 2. The two inputs had different band selections. The second selected ANT2 with bypass set. The firmware queued event 3, recalculated bypass and left the tuner active. With an uninterrupted synthetic ratio of 1.50 the tuner remained in state 5, C=101 for 1,000 more windows on each build. This state can repeat while measurement and bypass remain unchanged. The finite replay establishes non-progress under those conditions, not unlimited real RF transmission.

* A second input with ANT2 enabled for tuning advanced normally. Excluding ANT2 via the eligibility mask reproduced the stall for 50 windows.
* Re-keying the original input restored progress. With a dedicated RX antenna, receive bypass appeared during the gap and cleared on same-input TX.
* Removing signal for 81 windows reached failure state 13, including after the eligibility-mask stall. The loop does not defeat missing-RF detection.
* In 24 images the key filter passed TUNE during the receive gap and blocked it in TX. The oldest 2K blocked it in both during active tuning.

For an unexplained long cycle, check existing logs for input changes and an ATU status transition to bypass while tuning remains active. If there was only one input and relay activity continued, the slow-search explanation in the original study remains plausible. No live test is needed to review these indicators.

## Reproduction

Run `python bypass_manual.py "path/to/menu-lab"` with the matching 25 images, Unicorn, assertions enabled and tuning.csv alongside the script. [Bypass results](bypass.csv) list RAM and code offsets and outcomes. The script executes the decoded SPI input branches, intercepts queue submissions, replays event 3 through the filter and dispatcher, and runs the antenna refresh and search routines. It supplies synthetic assignments, detector sums and TX indications, skips peripheral and unrelated helpers and advances measurement windows. It does not write the bypass byte to create the stall. Manual page trials use Menu Lab's event entry with EEPROM calls recorded. No physical amplifier was operated.
