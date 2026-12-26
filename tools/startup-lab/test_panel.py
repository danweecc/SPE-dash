from panel import Panel, tk, sys
import socket

root = tk.Tk()
root.withdraw()
ui = Panel(root, sys.argv[1])
ui.setrun(False)
ui.r.advance(1900)
ui.draw()
assert "Standby" in ui.r.m.screen()[4]
ui.enable_model()
ui.advance(2)
ui.draw()
ui.disable_model()
ui.img.write("standby.png", format="png")
ui.tcp()
with socket.create_connection(("127.0.0.1", 17332), timeout=2) as s:
    s.sendall(bytes.fromhex("5555555555011111"))
    ui.advance(700)
    ui.draw()
    assert s.recv(6) == bytes.fromhex("aaaaaa011111")
    ui.img.write("setup.png", format="png")
    s.sendall(bytes.fromhex("5555555555018080"))
    ui.advance(480)
    data = b""
    while len(data) < 371:
        chunk = s.recv(371 - len(data))
        assert chunk
        data += chunk
    assert (
        data[9:329] == ui.r.m.lcd[3200:3520]
        and data[8] == ui.r.m.led
        and sum(data[7:-2]) & 65535 == int.from_bytes(data[-2:], "little")
    )
ui.tcp()
ui.which.current(2)
ui.val.insert(0, "abcd")
ui.write()
assert ui.read(0x4B0, 2) == b"\xab\xcd"
ui.step()
ui.draw()
root.update_idletasks()
print("Panel, LCD, loopback and virtual EEPROM passed")
ui.close()
