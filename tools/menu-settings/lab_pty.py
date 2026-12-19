"""Serve Menu Lab on a pseudo-terminal, so spe-server or the app's local mode can open it like an amp's serial port.
Usage: python lab_pty.py <build> <eeprom.json>   (SPE_LAB must point at Menu Lab; Linux/macOS only)
Prints the port path, then answers STATUS (a 1.3K in STANDBY), RCU_ON (the lab's screen) and menu keys.
LAB_KEY_MS and LAB_FRAME_MS delay the key echo and the screen reply, to time a run as on a real amp.
With LAB_COUNT set, prints a running count of keys and screen reads."""
import os, pty, sys, time, tty

from lab import LabDevice
from screen import rows


def status():
    data = b",13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,".ljust(67, b' ')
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
    while True:
        buf += os.read(master, 256)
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
            if code == 0x90:
                out = status()
            elif code == 0x80:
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
                out = bytes(f)
                frames += 1
                time.sleep(frame_s)
            elif n == 1 and code < 0x80:
                dev.press(code)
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
