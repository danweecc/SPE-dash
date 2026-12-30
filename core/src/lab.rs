//! Startup Lab only. No host selection, serial device or fallback to hardware.
use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, StopBits};
use std::io::{self, Read, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::sync::{
    atomic::{AtomicU64, Ordering},
    Arc,
};
use std::time::{Duration, Instant};

const MAX_US: u64 = 1_000_000_000_000_000;

/// Session-local monotonic time. Real devices and mock openers use host time.
#[derive(Clone, Default)]
pub struct Clock(Option<(Instant, Arc<AtomicU64>)>);
impl Clock {
    #[cfg(test)]
    pub fn controlled() -> (Self, Arc<AtomicU64>) {
        let ticks = Arc::new(AtomicU64::new(0));
        (Self(Some((Instant::now(), ticks.clone()))), ticks)
    }
    pub fn active(&self) -> bool {
        self.0.is_some()
    }
    pub fn at(&self, host: Instant) -> Instant {
        match &self.0 {
            None => host,
            Some((base, t)) => *base + Duration::from_micros(t.load(Ordering::Relaxed)),
        }
    }
    pub fn now(&self) -> Instant {
        self.at(Instant::now())
    }
}

pub fn offline_after(path: &str, ms: u64) -> u64 {
    if path == "LAB" {
        ms.max(2000)
    } else {
        ms
    }
}

pub fn timeout(path: &str, ms: u64, command: bool) -> u64 {
    if path == "LAB" {
        ms.max(if command { 300 } else { 500 })
    } else {
        ms
    }
}
struct Port {
    stream: TcpStream,
    baud: u32,
    ticks: Arc<AtomicU64>,
    last_progress: Instant,
    input: Vec<u8>,
    uart: std::collections::VecDeque<u8>,
}
pub fn open(baud: u32, clock: &mut Clock) -> serialport::Result<Box<dyn SerialPort>> {
    // Isolated loopback ports allow parallel simulator qualification. Never a remote host.
    let port = match std::env::var("SPE_LAB_PORT") {
        Ok(s) => s.parse::<u16>().ok().filter(|p| *p >= 1024)
            .ok_or_else(|| serialport::Error::new(serialport::ErrorKind::InvalidInput, "invalid SPE_LAB_PORT"))?,
        Err(_) => 17332,
    };
    open_at(baud, clock, port)
}

pub(crate) fn open_at(baud: u32, clock: &mut Clock, port: u16) -> serialport::Result<Box<dyn SerialPort>> {
    let mut stream = TcpStream::connect((Ipv4Addr::LOCALHOST, port))?;
    stream.set_nodelay(true)?;
    stream.set_read_timeout(Some(Duration::from_secs(2)))?;
    stream.set_write_timeout(Some(Duration::from_secs(1)))?;
    stream.write_all(b"SPELAB2\n")?;
    let mut reply = [0; 4];
    stream.read_exact(&mut reply)?;
    if reply != *b"LAB2" {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "wrong Startup Lab bridge").into());
    }
    let mut first = [0u8; 10];
    stream.read_exact(&mut first)?;
    if first[..2] != [4, 8] {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "missing initial LAB clock").into());
    }
    let initial = u64::from_le_bytes(first[2..].try_into().unwrap());
    if initial > MAX_US {
        return Err(io::Error::from(io::ErrorKind::InvalidData).into());
    }
    let ticks = Arc::new(AtomicU64::new(initial));
    *clock = Clock(Some((Instant::now(), ticks.clone())));
    stream.set_read_timeout(Some(Duration::from_millis(10)))?;
    Ok(Box::new(Port {
        stream,
        baud,
        ticks,
        last_progress: Instant::now(),
        input: Vec::new(),
        uart: Default::default(),
    }))
}
impl Port {
    fn frame(&mut self, tag: u8, b: &[u8]) -> io::Result<()> {
        let mut data = vec![tag, b.len() as u8];
        data.extend_from_slice(b);
        self.stream.write_all(&data)
    }
}
impl Read for Port {
    fn read(&mut self, b: &mut [u8]) -> io::Result<usize> {
        if b.is_empty() {
            return Ok(0);
        }
        if self.uart.is_empty() {
            let mut data = [0; 4096];
            let n = match self.stream.read(&mut data) {
                Ok(0) => return Err(io::ErrorKind::UnexpectedEof.into()),
                Err(e)
                    if matches!(
                        e.kind(),
                        io::ErrorKind::TimedOut | io::ErrorKind::WouldBlock
                    ) && self.last_progress.elapsed() > Duration::from_secs(15) =>
                {
                    return Err(io::Error::new(
                        io::ErrorKind::ConnectionAborted,
                        "LAB clock stalled",
                    ))
                }
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                    return Err(io::ErrorKind::TimedOut.into())
                }
                x => x?,
            };
            self.input.extend_from_slice(&data[..n]);
            while self.input.len() >= 2 {
                let end = 2 + self.input[1] as usize;
                if self.input.len() < end {
                    break;
                }
                let body = &self.input[2..end];
                match (self.input[0], body.len()) {
                    (1, _) => self.uart.extend(body),
                    (4, 8) => {
                        let us = u64::from_le_bytes(body.try_into().unwrap());
                        let old = self.ticks.load(Ordering::Relaxed);
                        if us < old || us > MAX_US {
                            return Err(io::ErrorKind::InvalidData.into());
                        }
                        if us > old {
                            self.last_progress = Instant::now();
                        }
                        self.ticks.store(us, Ordering::Relaxed);
                    }
                    _ => return Err(io::ErrorKind::InvalidData.into()),
                }
                self.input.drain(..end);
            }
        }
        if self.uart.is_empty() {
            return Err(io::ErrorKind::TimedOut.into());
        }
        self.uart.read(b)
    }
}
impl Write for Port {
    fn write(&mut self, b: &[u8]) -> io::Result<usize> {
        if b.is_empty() {
            return Ok(0);
        }
        let n = b.len().min(255);
        self.frame(1, &b[..n])?;
        Ok(n)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.stream.flush()
    }
}
#[rustfmt::skip]
impl SerialPort for Port {
    fn name(&self) -> Option<String> { Some("LAB".into()) }
    fn baud_rate(&self) -> serialport::Result<u32> { Ok(self.baud) }
    fn data_bits(&self) -> serialport::Result<DataBits> { Ok(DataBits::Eight) }
    fn flow_control(&self) -> serialport::Result<FlowControl> { Ok(FlowControl::None) }
    fn parity(&self) -> serialport::Result<Parity> { Ok(Parity::None) }
    fn stop_bits(&self) -> serialport::Result<StopBits> { Ok(StopBits::One) }
    fn timeout(&self) -> Duration { self.stream.read_timeout().ok().flatten().unwrap_or(Duration::from_millis(10)) }
    fn set_baud_rate(&mut self, baud: u32) -> serialport::Result<()> { self.baud = baud; Ok(()) }
    fn set_data_bits(&mut self, _: DataBits) -> serialport::Result<()> { Ok(()) }
    fn set_flow_control(&mut self, _: FlowControl) -> serialport::Result<()> { Ok(()) }
    fn set_parity(&mut self, _: Parity) -> serialport::Result<()> { Ok(()) }
    fn set_stop_bits(&mut self, _: StopBits) -> serialport::Result<()> { Ok(()) }
    fn set_timeout(&mut self, t: Duration) -> serialport::Result<()> { self.stream.set_read_timeout(Some(t))?; Ok(()) }
    fn write_request_to_send(&mut self, v: bool) -> serialport::Result<()> { self.frame(3, &[v as u8])?; Ok(()) }
    fn write_data_terminal_ready(&mut self, v: bool) -> serialport::Result<()> { self.frame(2, &[v as u8])?; Ok(()) }
    fn read_clear_to_send(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_data_set_ready(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_ring_indicator(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn read_carrier_detect(&mut self) -> serialport::Result<bool> { Ok(false) }
    fn bytes_to_read(&self) -> serialport::Result<u32> { Ok(0) }
    fn bytes_to_write(&self) -> serialport::Result<u32> { Ok(0) }
    fn clear(&self, _: ClearBuffer) -> serialport::Result<()> { Ok(()) }
    fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> { Err(io::Error::new(io::ErrorKind::Unsupported,"LAB is single reader").into()) }
    fn set_break(&self) -> serialport::Result<()> { Ok(()) }
    fn clear_break(&self) -> serialport::Result<()> { Ok(()) }
}
