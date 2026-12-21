"""Serve Menu Lab on a pseudo-terminal, so spe-server or the app's local mode can open it like an amp's serial port.
Usage: python lab_pty.py <build> <eeprom.json>   (SPE_LAB must point at Menu Lab; Linux/macOS only)
Prints the port path, then answers STATUS (a 1.3K in STANDBY), RCU_ON (the lab's screen) and menu keys.
LAB_KEY_MS and LAB_FRAME_MS delay the key echo and the screen reply, to time a run as on a real amp.
With LAB_COUNT set, prints a running count of keys and screen reads.
LAB_CUT_AFTER_KEYS=n simulates a power cut after n menu keys: no replies at all for LAB_CUT_SECS
(default forever), then the amp comes back at its home screen, as after switching on again.
LAB_SLOW_FRAMES=n: after each key the next n screen reads still show the screen from before it (the
real amp acts on a key after its ACK, slowly right after power-on).
LAB_CAT_ERROR_FILE=path: while that file exists the amp has a CAT error. When it appears the amp
drops out of any menu to its home screen (as the firmware does), and the home screen shows CAT ERROR."""
import os
import re, pty, sys, time, tty

from lab import LabDevice
from screen import rows, title


def status(operate=False, bank='A'):
    data = (b",13K,O," if operate else b",13K,S,") + b"R," + bank.encode() + b",1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,"
    data = data.ljust(67, b' ')
    s = sum(data)
    return bytes([0xaa, 0xaa, 0xaa, 0x43]) + data + bytes([s & 0xff, s >> 8 & 0xff]) + b',\r\n'


def main():
    dev = LabDevice(int(sys.argv[1]), sys.argv[2])
    master, slave = pty.openpty()
    tty.setraw(slave)
    print(os.ttyname(slave), flush=True)
    buf = b''
    key_s = float(os.environ.get('LAB_KEY_MS', 0)) / 1000
    frame_s = float(os.environ.get('LAB_FRAME_MS', 0)) / 1000
    keys = frames = storing = 0
    bank = 'A'  # as the home screen's status row last showed it (STATUS reports it)
    operate = False  # OPERATE / STANDBY (key 0x0D; the lab emulates the menus only)
    cut_after = int(os.environ.get('LAB_CUT_AFTER_KEYS', 0))
    cut_secs = float(os.environ.get('LAB_CUT_SECS', 1e9))
    cut_at = None
    slow = int(os.environ.get('LAB_SLOW_FRAMES', 0))
    lag = (0, None)
    cat_file = os.environ.get('LAB_CAT_ERROR_FILE')
    cat_was = False
    while True:
        buf += os.read(master, 256)
        if cut_at is not None:
            if time.time() - cut_at < cut_secs:
                buf = b''
                continue  # power is off: nothing answers
            print('power back', flush=True)
            dev = LabDevice(int(sys.argv[1]), sys.argv[2])  # boots from its EEPROM, home screen
            cut_at = None
            cut_after = 0
            buf = b''
            continue
        while True:
            i = buf.find(b'\x55\x55\x55')
            if i < 0 or len(buf) < i + 6:
                buf = buf[i:] if i >= 0 else buf[-2:]
                break
            n = buf[i + 3]
            if len(buf) < i + 4 + n + 1:
                break
            code = buf[i + 4]
            buf = buf[i + 5 + n:]
            cat = bool(cat_file) and os.path.exists(cat_file)
            if cat and not cat_was and title(dev.screen()) != 'HOME':
                print('CAT ERROR: back to the home screen', flush=True)
                dev.press(0x0C)
                lag = (0, None)
            cat_was = cat
            if code == 0x90:
                out = status(operate, bank)
            elif code == 0x0D and n == 1:
                operate = not operate
                out = bytes([0xaa, 0xaa, 0xaa, 0x01, code, code])
            elif code == 0x80:
                if lag[0] > 0:
                    lag = (lag[0] - 1, lag[1])
                    f = lag[1]
                else:
                    f = dev.screen()
                if 'STORING DATA' in ''.join(rows(f)):
                    # The lab has no timers: show STORING DATA for two reads (as a real amp shows
                    # it for a while), then finish the save.
                    storing += 1
                    if storing > 2:
                        f = dev.after_store()
                        storing = 0
                else:
                    storing = 0
                if cat and title(f) == 'HOME':
                    f = bytearray(f)
                    for r in (1, 2, 3):  # as the firmware draws it: rows 1-3 cleared, the message on row 2
                        text = ' CAT ERROR' if r == 2 else ''
                        for c in range(40):
                            f[9 + r * 40 + c] = ord(text[c]) - 32 if c < len(text) else 0
                out = bytes(f)
                frames += 1
                time.sleep(frame_s)
            elif n == 1 and code < 0x80:
                if cut_after and keys >= cut_after:
                    print(f'power cut after {keys} keys', flush=True)
                    cut_at = time.time()
                    continue
                before = dev.screen()
                dev.press(code)
                if slow:
                    lag = (slow, before)
                # The lab's home screen has no status rows: take the bank from the bank page.
                found = re.findall(r'\[\*\] BNK ([AB])', ' '.join(rows(dev.screen())))
                if len(found) == 1:
                    bank = found[0]
                out = bytes([0xaa, 0xaa, 0xaa, 0x01, code, code])
                keys += 1
                time.sleep(key_s)
            else:
                continue  # other host commands: no reply
            os.write(master, out)
            if os.environ.get('LAB_COUNT') and code != 0x90:
                print(f'keys {keys} screens {frames}', flush=True)


if __name__ == '__main__':
    main()
