//! FTDI D2XX ("USB ID") connection: the amp's FTDI chip opened directly by its serial number,
//! for amps set to USB ID mode, where Windows makes no COM port. Windows only: FTDI's driver
//! installs ftd2xx.dll with the chip's driver, and we load it at run time (nothing to link or ship;
//! without it there are no D2XX devices, and [`scan`] says why). On macOS and Linux the system's own FTDI driver
//! makes a serial port (/dev/cu.usbserial-…, /dev/ttyUSB0) whatever the chip's driver setting.
//!
//! A D2XX device's port name is "FTDI:" + the chip's serial number, e.g. "FTDI:A6008XYZ". It
//! goes through the same code as a serial port: [`open`] returns a `serialport::SerialPort`.

pub const PREFIX: &str = "FTDI:";

/// One FTDI chip seen through D2XX.
#[derive(Clone, Debug, PartialEq)]
pub struct Device {
    pub serial: String,
    pub description: String,
    /// Open in some program (this one included): D2XX doesn't report its serial number then.
    pub open: bool,
}

/// What a look for D2XX chips found.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Scan {
    pub devices: Vec<Device>,
    /// Why there are none, when the driver couldn't be asked.
    pub error: Option<String>,
}

/// The serial number in a D2XX port name ("FTDI:A6008XYZ" -> "A6008XYZ"), if it is one.
pub fn serial_of(path: &str) -> Option<&str> {
    let s = path.get(..PREFIX.len()).filter(|p| p.eq_ignore_ascii_case(PREFIX)).map(|_| &path[PREFIX.len()..])?;
    // FTDI serial numbers: up to 16 printable characters, nearly always letters and digits.
    (!s.is_empty() && s.len() <= 16 && s.bytes().all(|b| b.is_ascii_graphic())).then_some(s)
}

/// A port name as the dashboards show it: an FTDI D2XX port by its bare serial number
/// ("FTDI:A6008XYZ" -> "A6008XYZ"), any other port as it is.
pub fn display(path: &str) -> &str {
    serial_of(path).unwrap_or(path)
}

pub fn port_name(serial: &str) -> String {
    format!("{PREFIX}{serial}")
}

/// A COM port's USB serial number belongs to this D2XX chip. Windows reports the VCP's serial
/// number with the port letter added (chip "A6008XYZ" -> COM port "A6008XYZA").
pub fn same_chip(com_serial: &str, d2xx_serial: &str) -> bool {
    com_serial.eq_ignore_ascii_case(d2xx_serial)
        || (com_serial.len() == d2xx_serial.len() + 1
            && com_serial[..d2xx_serial.len()].eq_ignore_ascii_case(d2xx_serial)
            && com_serial.as_bytes()[d2xx_serial.len()].is_ascii_alphabetic())
}

#[cfg(windows)]
pub use win::{open, scan};

#[cfg(not(windows))]
pub fn scan() -> Scan {
    Scan::default()
}

#[cfg(not(windows))]
pub fn open(path: &str, _baud: u32) -> serialport::Result<Box<dyn serialport::SerialPort>> {
    Err(serialport::Error::new(
        serialport::ErrorKind::NoDevice,
        format!("{path}: FTDI D2XX connections are for Windows; here the amp shows up as a serial port, choose that instead"),
    ))
}

#[cfg(windows)]
mod win {
    use super::{Device, Scan};
    use serialport::{ClearBuffer, DataBits, Error, ErrorKind, FlowControl, Parity, SerialPort, StopBits};
    use std::ffi::c_void;
    use std::io;
    use std::path::PathBuf;
    use std::sync::OnceLock;
    use std::time::Duration;

    type Handle = *mut c_void;
    type Status = u32;
    const OK: Status = 0;

    const OPEN_BY_SERIAL_NUMBER: u32 = 1;
    const FLAGS_OPENED: u32 = 1;
    const BITS_8: u8 = 8;
    const STOP_BITS_1: u8 = 0;
    const PARITY_NONE: u8 = 0;
    const FLOW_NONE: u16 = 0;
    const PURGE_RX: u32 = 1;
    const PURGE_TX: u32 = 2;
    /// Writes are a few bytes at 115200 baud: if one hasn't gone in this long the link is stuck.
    const WRITE_TIMEOUT_MS: u32 = 500;

    /// The functions we use from ftd2xx.dll (all WINAPI).
    struct Api {
        _lib: libloading::Library,
        create_device_info_list: unsafe extern "system" fn(*mut u32) -> Status,
        get_device_info_detail:
            unsafe extern "system" fn(u32, *mut u32, *mut u32, *mut u32, *mut u32, *mut u8, *mut u8, *mut Handle) -> Status,
        open_ex: unsafe extern "system" fn(*const c_void, u32, *mut Handle) -> Status,
        close: unsafe extern "system" fn(Handle) -> Status,
        read: unsafe extern "system" fn(Handle, *mut c_void, u32, *mut u32) -> Status,
        write: unsafe extern "system" fn(Handle, *const c_void, u32, *mut u32) -> Status,
        set_baud_rate: unsafe extern "system" fn(Handle, u32) -> Status,
        set_data_characteristics: unsafe extern "system" fn(Handle, u8, u8, u8) -> Status,
        set_flow_control: unsafe extern "system" fn(Handle, u16, u8, u8) -> Status,
        set_timeouts: unsafe extern "system" fn(Handle, u32, u32) -> Status,
        set_dtr: unsafe extern "system" fn(Handle) -> Status,
        clr_dtr: unsafe extern "system" fn(Handle) -> Status,
        set_rts: unsafe extern "system" fn(Handle) -> Status,
        clr_rts: unsafe extern "system" fn(Handle) -> Status,
        get_modem_status: unsafe extern "system" fn(Handle, *mut u32) -> Status,
        get_queue_status: unsafe extern "system" fn(Handle, *mut u32) -> Status,
        purge: unsafe extern "system" fn(Handle, u32) -> Status,
        set_break_on: unsafe extern "system" fn(Handle) -> Status,
        set_break_off: unsafe extern "system" fn(Handle) -> Status,
    }

    /// ftd2xx.dll, kept once loaded. A failure isn't kept: Windows may install the driver while
    /// we run, when the amp is first plugged in.
    fn api() -> Result<&'static Api, String> {
        static API: OnceLock<Api> = OnceLock::new();
        if let Some(a) = API.get() {
            return Ok(a);
        }
        let a = unsafe { load() }?;
        Ok(API.get_or_init(|| a))
    }

    /// The DLL's copies inside the installed FTDI driver packages, newest first. Some makers'
    /// packages put only a 32-bit ftd2xx.dll in System32 (SPE's Term is happy, we can't load it)
    /// or none at all, while the package itself holds the 64-bit one as ftd2xx64.dll.
    fn driver_store() -> Vec<PathBuf> {
        let root = std::env::var_os("SystemRoot").unwrap_or_else(|| "C:\\Windows".into());
        let repo = PathBuf::from(root).join("System32\\DriverStore\\FileRepository");
        let mut packages: Vec<_> = std::fs::read_dir(repo)
            .into_iter()
            .flatten()
            .flatten()
            .filter(|d| d.file_name().to_string_lossy().to_ascii_lowercase().starts_with("ftdibus.inf_"))
            .map(|d| (d.metadata().and_then(|m| m.modified()).ok(), d.path()))
            .collect();
        packages.sort_by(|a, b| b.cmp(a));
        packages
            .into_iter()
            .flat_map(|(_, p)| ["amd64\\ftd2xx64.dll", "amd64\\ftd2xx.dll", "ftd2xx64.dll", "ftd2xx.dll"].map(|f| p.join(f)))
            .filter(|f| f.is_file())
            .collect()
    }

    /// Only from Windows' own System32 folder (the driver store is in it too), never from the
    /// program's folder or the current directory.
    unsafe fn load() -> Result<Api, String> {
        use libloading::os::windows::{Library, LOAD_LIBRARY_SEARCH_SYSTEM32};
        let first = match Library::load_with_flags("ftd2xx.dll", LOAD_LIBRARY_SEARCH_SYSTEM32) {
            Ok(l) => return symbols(l.into()),
            Err(e) => e,
        };
        for f in driver_store() {
            if let Ok(l) = Library::load_with_flags(&f, LOAD_LIBRARY_SEARCH_SYSTEM32) {
                return symbols(l.into());
            }
        }
        // The system's own words are in the source: "not found", or "not a valid Win32 application".
        let why = std::error::Error::source(&first).map_or_else(|| first.to_string(), |s| s.to_string());
        Err(format!("FTDI's 64-bit driver file ftd2xx.dll can't be loaded: install FTDI's USB driver ({why})"))
    }

    unsafe fn symbols(lib: libloading::Library) -> Result<Api, String> {
        macro_rules! sym {
            ($name:literal) => {
                *lib.get(concat!($name, "\0").as_bytes()).map_err(|e| format!("ftd2xx.dll has no {}: {e}", $name))?
            };
        }
        Ok(Api {
            create_device_info_list: sym!("FT_CreateDeviceInfoList"),
            get_device_info_detail: sym!("FT_GetDeviceInfoDetail"),
            open_ex: sym!("FT_OpenEx"),
            close: sym!("FT_Close"),
            read: sym!("FT_Read"),
            write: sym!("FT_Write"),
            set_baud_rate: sym!("FT_SetBaudRate"),
            set_data_characteristics: sym!("FT_SetDataCharacteristics"),
            set_flow_control: sym!("FT_SetFlowControl"),
            set_timeouts: sym!("FT_SetTimeouts"),
            set_dtr: sym!("FT_SetDtr"),
            clr_dtr: sym!("FT_ClrDtr"),
            set_rts: sym!("FT_SetRts"),
            clr_rts: sym!("FT_ClrRts"),
            get_modem_status: sym!("FT_GetModemStatus"),
            get_queue_status: sym!("FT_GetQueueStatus"),
            purge: sym!("FT_Purge"),
            set_break_on: sym!("FT_SetBreakOn"),
            set_break_off: sym!("FT_SetBreakOff"),
            _lib: lib,
        })
    }

    /// FT_STATUS as text. The busy and not-found wordings are what the port-open advice looks for.
    fn status_text(st: Status) -> &'static str {
        match st {
            1 => "invalid handle",
            2 => "device not found",
            3 => "device busy: open in another program, or unplugged (FT_DEVICE_NOT_OPENED)",
            4 => "I/O error",
            5 => "insufficient resources",
            6 => "invalid parameter",
            7 => "invalid baud rate",
            _ => "FTDI driver error",
        }
    }

    fn check(st: Status, what: &str) -> serialport::Result<()> {
        if st == OK {
            return Ok(());
        }
        let kind = match st {
            2 | 3 => ErrorKind::NoDevice,
            6 | 7 => ErrorKind::InvalidInput,
            _ => ErrorKind::Io(io::ErrorKind::Other),
        };
        Err(Error::new(kind, format!("{what}: {} ({st})", status_text(st))))
    }

    fn cstr(b: &[u8]) -> String {
        let end = b.iter().position(|&c| c == 0).unwrap_or(b.len());
        String::from_utf8_lossy(&b[..end]).trim().to_string()
    }

    /// The FTDI chips the D2XX driver sees.
    pub fn scan() -> Scan {
        let failed = |e: String| Scan { devices: Vec::new(), error: Some(e) };
        let api = match api() {
            Ok(a) => a,
            Err(e) => return failed(e),
        };
        let mut n = 0u32;
        if let Err(e) = check(unsafe { (api.create_device_info_list)(&mut n) }, "listing FTDI chips") {
            return failed(e.description);
        }
        let devices = (0..n.min(64))
            .filter_map(|i| {
                let (mut flags, mut ty, mut id, mut loc) = (0u32, 0u32, 0u32, 0u32);
                let (mut serial, mut desc) = ([0u8; 16], [0u8; 64]);
                let mut h: Handle = std::ptr::null_mut();
                let st = unsafe {
                    (api.get_device_info_detail)(
                        i, &mut flags, &mut ty, &mut id, &mut loc, serial.as_mut_ptr(), desc.as_mut_ptr(), &mut h,
                    )
                };
                (st == OK).then(|| Device {
                    serial: cstr(&serial),
                    description: cstr(&desc),
                    open: flags & FLAGS_OPENED != 0,
                })
            })
            .collect();
        Scan { devices, error: None }
    }

    /// Opens "FTDI:<serial>" at `baud`, 8N1, no flow control, 10 ms read timeout (like the serial
    /// ports), DTR and RTS as the driver leaves them (the amp loop sets both on open).
    pub fn open(path: &str, baud: u32) -> serialport::Result<Box<dyn SerialPort>> {
        let serial = super::serial_of(path)
            .ok_or_else(|| Error::new(ErrorKind::InvalidInput, format!("{path}: not an FTDI serial number")))?;
        let api = api().map_err(|e| Error::new(ErrorKind::NoDevice, e))?;
        let c = std::ffi::CString::new(serial).unwrap();
        let mut h: Handle = std::ptr::null_mut();
        check(unsafe { (api.open_ex)(c.as_ptr().cast(), OPEN_BY_SERIAL_NUMBER, &mut h) }, "opening FTDI chip")?;
        let mut port = D2xxPort { api, h, name: super::port_name(serial), baud, timeout: Duration::from_millis(10) };
        unsafe {
            check((api.set_baud_rate)(h, baud), "setting baud rate")?;
            check((api.set_data_characteristics)(h, BITS_8, STOP_BITS_1, PARITY_NONE), "setting 8N1")?;
            check((api.set_flow_control)(h, FLOW_NONE, 0, 0), "setting flow control")?;
            check((api.purge)(h, PURGE_RX | PURGE_TX), "clearing buffers")?;
        }
        port.apply_timeouts()?;
        Ok(Box::new(port))
    }

    struct D2xxPort {
        api: &'static Api,
        h: Handle,
        name: String,
        baud: u32,
        timeout: Duration,
    }

    // The handle is used by one thread at a time (the amp loop owns the port).
    unsafe impl Send for D2xxPort {}

    impl Drop for D2xxPort {
        fn drop(&mut self) {
            unsafe { (self.api.close)(self.h) };
        }
    }

    impl D2xxPort {
        fn apply_timeouts(&mut self) -> serialport::Result<()> {
            let ms = self.timeout.as_millis().clamp(1, u32::MAX as u128) as u32;
            check(unsafe { (self.api.set_timeouts)(self.h, ms, WRITE_TIMEOUT_MS) }, "setting timeouts")
        }

        fn queued(&self) -> serialport::Result<u32> {
            let mut n = 0u32;
            check(unsafe { (self.api.get_queue_status)(self.h, &mut n) }, "reading queue")?;
            Ok(n)
        }

        fn modem_bit(&self, bit: u32) -> serialport::Result<bool> {
            let mut s = 0u32;
            check(unsafe { (self.api.get_modem_status)(self.h, &mut s) }, "reading modem status")?;
            Ok(s & bit != 0)
        }

        fn line(&self, on: bool, set: unsafe extern "system" fn(Handle) -> Status, clr: unsafe extern "system" fn(Handle) -> Status) -> serialport::Result<()> {
            check(unsafe { if on { set(self.h) } else { clr(self.h) } }, "setting control line")
        }
    }

    fn io_err(e: Error) -> io::Error {
        io::Error::other(e.description)
    }

    impl io::Read for D2xxPort {
        /// Returns what has arrived; with nothing waiting, blocks up to the timeout for the
        /// first byte (then TimedOut), like a serial port.
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            if buf.is_empty() {
                return Ok(0);
            }
            let waiting = self.queued().map_err(io_err)? as usize;
            let want = if waiting == 0 { 1 } else { waiting.min(buf.len()) };
            let mut got = 0u32;
            check(unsafe { (self.api.read)(self.h, buf.as_mut_ptr().cast(), want as u32, &mut got) }, "read")
                .map_err(io_err)?;
            if got == 0 {
                return Err(io::Error::new(io::ErrorKind::TimedOut, "read timed out"));
            }
            Ok(got as usize)
        }
    }

    impl io::Write for D2xxPort {
        fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
            let mut done = 0u32;
            check(unsafe { (self.api.write)(self.h, buf.as_ptr().cast(), buf.len() as u32, &mut done) }, "write")
                .map_err(io_err)?;
            if done == 0 && !buf.is_empty() {
                return Err(io::Error::new(io::ErrorKind::TimedOut, "write timed out"));
            }
            Ok(done as usize)
        }

        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    impl SerialPort for D2xxPort {
        fn name(&self) -> Option<String> {
            Some(self.name.clone())
        }
        fn baud_rate(&self) -> serialport::Result<u32> {
            Ok(self.baud)
        }
        fn data_bits(&self) -> serialport::Result<DataBits> {
            Ok(DataBits::Eight)
        }
        fn flow_control(&self) -> serialport::Result<FlowControl> {
            Ok(FlowControl::None)
        }
        fn parity(&self) -> serialport::Result<Parity> {
            Ok(Parity::None)
        }
        fn stop_bits(&self) -> serialport::Result<StopBits> {
            Ok(StopBits::One)
        }
        fn timeout(&self) -> Duration {
            self.timeout
        }
        fn set_baud_rate(&mut self, baud: u32) -> serialport::Result<()> {
            check(unsafe { (self.api.set_baud_rate)(self.h, baud) }, "setting baud rate")?;
            self.baud = baud;
            Ok(())
        }
        fn set_data_bits(&mut self, d: DataBits) -> serialport::Result<()> {
            unsupported(d == DataBits::Eight)
        }
        fn set_flow_control(&mut self, f: FlowControl) -> serialport::Result<()> {
            unsupported(f == FlowControl::None)
        }
        fn set_parity(&mut self, p: Parity) -> serialport::Result<()> {
            unsupported(p == Parity::None)
        }
        fn set_stop_bits(&mut self, s: StopBits) -> serialport::Result<()> {
            unsupported(s == StopBits::One)
        }
        fn set_timeout(&mut self, t: Duration) -> serialport::Result<()> {
            self.timeout = t;
            self.apply_timeouts()
        }
        fn write_request_to_send(&mut self, on: bool) -> serialport::Result<()> {
            self.line(on, self.api.set_rts, self.api.clr_rts)
        }
        fn write_data_terminal_ready(&mut self, on: bool) -> serialport::Result<()> {
            self.line(on, self.api.set_dtr, self.api.clr_dtr)
        }
        fn read_clear_to_send(&mut self) -> serialport::Result<bool> {
            self.modem_bit(0x10)
        }
        fn read_data_set_ready(&mut self) -> serialport::Result<bool> {
            self.modem_bit(0x20)
        }
        fn read_ring_indicator(&mut self) -> serialport::Result<bool> {
            self.modem_bit(0x40)
        }
        fn read_carrier_detect(&mut self) -> serialport::Result<bool> {
            self.modem_bit(0x80)
        }
        fn bytes_to_read(&self) -> serialport::Result<u32> {
            self.queued()
        }
        fn bytes_to_write(&self) -> serialport::Result<u32> {
            Ok(0)
        }
        fn clear(&self, which: ClearBuffer) -> serialport::Result<()> {
            let mask = match which {
                ClearBuffer::Input => PURGE_RX,
                ClearBuffer::Output => PURGE_TX,
                ClearBuffer::All => PURGE_RX | PURGE_TX,
            };
            check(unsafe { (self.api.purge)(self.h, mask) }, "clearing buffers")
        }
        fn try_clone(&self) -> serialport::Result<Box<dyn SerialPort>> {
            Err(Error::new(ErrorKind::Unknown, "an FTDI D2XX connection can't be cloned"))
        }
        fn set_break(&self) -> serialport::Result<()> {
            check(unsafe { (self.api.set_break_on)(self.h) }, "setting break")
        }
        fn clear_break(&self) -> serialport::Result<()> {
            check(unsafe { (self.api.set_break_off)(self.h) }, "clearing break")
        }
    }

    fn unsupported(ok: bool) -> serialport::Result<()> {
        if ok {
            Ok(())
        } else {
            Err(Error::new(ErrorKind::InvalidInput, "the amp link is always 8N1 without flow control"))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn port_names() {
        assert_eq!(serial_of("FTDI:A6008XYZ"), Some("A6008XYZ"));
        assert_eq!(serial_of("ftdi:A6008XYZ"), Some("A6008XYZ"));
        assert_eq!(serial_of("FTDI:SPE-1_3K"), Some("SPE-1_3K"));
        assert_eq!(serial_of("FTDI:"), None);
        assert_eq!(serial_of("FTDI:A6 08"), None);
        assert_eq!(serial_of("FTDI:12345678901234567"), None);
        assert_eq!(serial_of("COM3"), None);
        assert_eq!(serial_of("FT"), None);
        assert_eq!(port_name("A6008XYZ"), "FTDI:A6008XYZ");
        assert_eq!(display("FTDI:A6008XYZ"), "A6008XYZ");
        assert_eq!(display("COM3"), "COM3");
    }

    #[test]
    fn com_port_of_same_chip() {
        assert!(same_chip("A6008XYZA", "A6008XYZ"));
        assert!(same_chip("A6008XYZ", "A6008XYZ"));
        assert!(!same_chip("A6008XYZ1", "A6008XYZ"));
        assert!(!same_chip("B6008XYZA", "A6008XYZ"));
        assert!(!same_chip("A6008", "A6008XYZ"));
    }
}
