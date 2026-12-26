"""Atomic edits of a private virtual image. No host or serial transport."""
from dataclasses import dataclass
from ee_audit import checkpoint

PREFS = {"BEEP":2, "START":4, "Temperature units":8}


@dataclass(frozen=True)
class Edit:
    before: bytes
    offset: int
    value: bytes

    def __post_init__(self):
        if len(self.before)!=0x40000 or not self.value or not 0<=self.offset<=len(self.before)-len(self.value):
            raise ValueError("Invalid EEPROM range")

    @property
    def old(self):
        return self.before[self.offset:self.offset+len(self.value)]

    def preview(self):
        rows=[f"{self.offset+i:05X}   {a:02X} -> {b:02X}" for i,(a,b) in enumerate(zip(self.old,self.value)) if a!=b]
        if not rows:
            raise ValueError("No bytes changed")
        return "\n".join(rows[:16]+([f"... {len(rows)-16} more"] if len(rows)>16 else []))

    def commit(self, memory, folder, name):
        self.preview()
        if bytes(memory)!=self.before:
            raise ValueError("EEPROM changed since preview. Read it again.")
        path=checkpoint(self.before,folder,name)
        end=self.offset+len(self.value)
        expected=self.before[:self.offset]+self.value+self.before[end:]
        memory[self.offset:end]=self.value
        if bytes(memory)!=expected:
            memory[:]=self.before
            raise IOError("Readback failed. Original virtual image restored.")
        return path


def preference(memory, key):
    old=memory[1]
    if old==255:
        raise ValueError("Erased preference byte. Initialize via SET and save first.")
    return Edit(bytes(memory),1,bytes([old^PREFS[key]]))
