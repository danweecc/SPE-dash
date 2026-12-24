"""Line protocol so the Rust engine (core/src/menu) can drive Menu Lab in tests.
Usage: python lab_bridge.py <build> <eeprom.json>   (SPE_LAB must point at Menu Lab)
stdin: 'p XX' press key (hex), 's' screen, 'a' after_store, 'w' EEPROM write requests since start. stdout: one hex frame
(or a number) per line, 'E <message>' on error."""
import sys

from lab import LabDevice


def main():
    dev = LabDevice(int(sys.argv[1]), sys.argv[2], series=int(sys.argv[3]) if len(sys.argv)>3 else None)
    requests = 0
    out = sys.stdout
    for line in sys.stdin:
        cmd = line.split()
        try:
            if not cmd:
                continue
            if cmd[0] == 'p':
                f = dev.press(int(cmd[1], 16))
                requests += len(dev.nv.history[-1]['writes'])
            elif cmd[0] == 's':
                f = dev.screen()
            elif cmd[0] == 'a':
                f = dev.after_store()
            elif cmd[0] == 'w':
                out.write(f'{requests}\n'); out.flush(); continue
            else:
                raise ValueError(cmd[0])
            out.write(bytes(f).hex() + '\n')
        except Exception as e:  # report, keep serving
            out.write(f'E {type(e).__name__}: {e}\n')
        out.flush()


if __name__ == '__main__':
    main()
