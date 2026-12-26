//! Startup Lab only. No host selection, serial device or fallback to hardware.
use serialport::{ClearBuffer, DataBits, FlowControl, Parity, SerialPort, StopBits};
use std::io::{self, Read, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::time::Duration;

pub fn offline_after(path: &str, ms: u64) -> u64 {
    if path == "LAB" {
        ms.max(8000)
    } else {
        ms
    }
}

pub fn timeout(path: &str, ms: u64, command: bool) -> u64 {
    if path == "LAB" {
        ms.max(if command { 1800 } else { 3000 })
    } else {
        ms
    }
}
struct Port {
    stream: TcpStream,
    baud: u32,
}
pub fn open(baud: u32) -> serialport::Result<Box<dyn SerialPort>> {
    let mut stream = TcpStream::connect((Ipv4Addr::LOCALHOST, 17332))?;
    stream.set_nodelay(true)?;
    stream.set_read_timeout(Some(Duration::from_secs(2)))?;
    stream.set_write_timeout(Some(Duration::from_secs(1)))?;
    stream.write_all(b"SPELAB1\n")?;
    let mut reply = [0; 4];
    stream.read_exact(&mut reply)?;
    if reply != *b"LAB1" {
        return Err(io::Error::new(io::ErrorKind::InvalidData, "wrong Startup Lab bridge").into());
    }
    stream.set_read_timeout(Some(Duration::from_millis(10)))?;
    Ok(Box::new(Port { stream, baud }))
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
        match self.stream.read(b) {
            Ok(0) if !b.is_empty() => Err(io::ErrorKind::UnexpectedEof.into()),
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => Err(io::ErrorKind::TimedOut.into()),
            x => x,
        }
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
    fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> { Ok(Box::new(Port { stream: self.stream.try_clone()?, baud:self.baud })) }
    fn set_break(&self) -> serialport::Result<()> { Ok(()) }
    fn clear_break(&self) -> serialport::Result<()> { Ok(()) }
}
