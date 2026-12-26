"""Optional loopback integration check. Only a temporary copy of spe-core is built."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from bridge import Bridge
from lab import Rig

ROOT = Path(__file__).resolve().parent
CARGO = shutil.which("cargo") or Path.home() / ".cargo/bin/cargo.exe"


def prepare(tmp):
    src = ROOT.parents[1] / "core"
    for n in ("src", "menu-libs"):
        shutil.copytree(src / n, tmp / n)
    for n in ("Cargo.toml", "Cargo.lock"):
        shutil.copy(src / n, tmp / n)
    p = tmp / "src/amp.rs"
    s = p.read_text(encoding="utf8")
    # Use the existing test-only port settings, replacing only the byte transport.
    lo = s.index("    struct LabPort;")
    hi = s.index("    impl SerialPort for LabPort", lo)
    s = (
        s[:lo]
        + """    struct LabPort(std::net::TcpStream);
    impl Read for LabPort {
        fn read(&mut self, b: &mut [u8]) -> std::io::Result<usize> {
            self.0.read(b).map_err(|e| if e.kind()==std::io::ErrorKind::WouldBlock {
                std::io::ErrorKind::TimedOut.into()
            } else {e})
        }
    }
    impl Write for LabPort {
        fn write(&mut self,b:&[u8])->std::io::Result<usize>{self.0.write(b)}
        fn flush(&mut self)->std::io::Result<()>{self.0.flush()}
    }
"""
        + s[hi:]
    )
    s = s.replace(
        "Ok(Box::new(LabPort))", "Ok(Box::new(LabPort(self.0.try_clone()?)))", 1
    )
    s = s.replace(
        "Ok(Box::new(LabPort))",
        """let p:u16=std::env::var("BENCH_PORT").unwrap().parse().unwrap();
        let stream=std::net::TcpStream::connect((std::net::Ipv4Addr::LOCALHOST,p))?;
        stream.set_read_timeout(Some(Duration::from_millis(10)))?;
        stream.set_nodelay(true)?;
        Ok(Box::new(LabPort(stream)))""",
        1,
    )
    start = s.index(
        "        let mut cfg = Config::default();",
        s.index("fn settings_jobs_through_the_amp_link"),
    )
    end = s.index("        let id = ask(", start)
    idx = s.index("    #[test]", s.index("fn open_lab("))
    s = (
        s[:idx]
        + """    #[test]
    fn startup_lab_loopback() {
        let dir=std::env::current_dir().unwrap();
"""
        + s[start:end]
        .replace(
            "amp.opener = open_lab;",
            "amp.cfg.response_timeout_ms=3000; amp.cfg.cmd_ack_timeout_ms=1800; amp.opener = open_lab;",
        )
        .replace("let (feed, mut sub)", "let (feed, _sub)")
        .replace("let h =", "let _h =")
        + """        println!("LIVE {}",out.latest.lock().unwrap());
        let id=ask(json!({"action":"identify"}));
        println!("IDENTIFY {id}");
        assert_eq!(id["ok"],true);
    }
"""
        + s[idx:]
    )
    if (
        "LAB.lock()"
        in s[
            s.index("    struct LabPort(") : s.index("    impl SerialPort for LabPort")
        ]
        or "amp.opener = open_lab;"
        not in s[s.index("fn startup_lab_loopback") :][:2000]
    ):
        raise ValueError("Unsupported spe-core test layout")
    p.write_text(s, encoding="utf8")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python dash_check.py path-to-supported-package")
    path = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        prepare(tmp)
        cmd = [str(CARGO), "test", "--locked", "--lib", "startup_lab_loopback"]
        subprocess.run(cmd + ["--no-run"], cwd=tmp, check=True)
        rig = Rig(path)
        rig.advance(2100)
        original = rig.send

        def send(data):
            print(
                rig.time,
                data.hex(),
                len(rig.m.tx[1]),
                rig.m.screen()[0].strip(),
                flush=True,
            )
            original(data)

        rig.send = send
        bridge = Bridge(0)
        port = bridge.server.getsockname()[1]
        proc = subprocess.Popen(
            cmd + ["--", "--nocapture"],
            cwd=tmp,
            env={**os.environ, "BENCH_PORT": str(port)},
        )
        try:
            deadline = time.monotonic() + 90
            while proc.poll() is None and time.monotonic() < deadline:
                bridge.poll(rig)
                rig.step()
            print(
                "Virtual time",
                rig.time,
                "UART bytes",
                len(rig.m.tx[1]),
                "LCD",
                rig.m.screen()[-1],
            )
            if proc.poll() is None:
                raise TimeoutError("dashboard test")
            if proc.returncode:
                raise SystemExit(proc.returncode)
        finally:
            bridge.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    main()
