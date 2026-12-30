//! Linux under WSL: show the window through X11 instead of Wayland. WSL's display program
//! (Weston) crashes when a Wayland window's title bar memory grows and moves while it draws,
//! which the window toolkit does at every start, and the app then quit ("Connection reset by
//! peer"). X11 windows don't take that path. Only WSL is changed: everywhere else, and in WSL
//! when X11 can't be used, the toolkit chooses as before.

use std::ffi::{c_char, c_int, c_void, CStr};

/// What winit loads for an X11 window. It stops the app if libxkbcommon-x11 is missing.
const X11_LIBS: [&CStr; 5] = [c"libX11-xcb.so.1", c"libXcursor.so.1", c"libXi.so.6", c"libxkbcommon.so.0", c"libxkbcommon-x11.so.0"];

/// Whether to ask for X11: running under WSL, and X11 works.
pub fn use_x11() -> bool {
    let release = std::fs::read_to_string("/proc/sys/kernel/osrelease").unwrap_or_default();
    if !is_wsl(&release, std::env::var_os("WSL_DISTRO_NAME").is_some()) {
        return false;
    }
    let ok = x11_works();
    if !ok {
        spe_core::log!("window: X11 can't be used under WSL (is libxkbcommon-x11-0 installed?), leaving the choice to the system");
    }
    ok
}

/// WSL's kernel names Microsoft in its release; WSL_DISTRO_NAME covers a kernel built by the user.
fn is_wsl(release: &str, distro_set: bool) -> bool {
    distro_set || release.to_ascii_lowercase().contains("microsoft")
}

/// Whether the X11 libraries are there and the X server answers.
fn x11_works() -> bool {
    type Open = unsafe extern "C" fn(*const c_char) -> *mut c_void;
    type Close = unsafe extern "C" fn(*mut c_void) -> c_int;
    let load = |name: &CStr| unsafe { libc::dlopen(name.as_ptr(), libc::RTLD_LAZY) };
    let x11 = load(c"libX11.so.6");
    if x11.is_null() || X11_LIBS.iter().any(|l| load(l).is_null()) {
        return false;
    }
    // SAFETY: both functions have had these signatures in every libX11; a null name means $DISPLAY.
    // The libraries stay loaded: winit uses them next.
    unsafe {
        let (open, close) = (libc::dlsym(x11, c"XOpenDisplay".as_ptr()), libc::dlsym(x11, c"XCloseDisplay".as_ptr()));
        if open.is_null() || close.is_null() {
            return false;
        }
        let display = std::mem::transmute::<*mut c_void, Open>(open)(std::ptr::null());
        if display.is_null() {
            return false;
        }
        std::mem::transmute::<*mut c_void, Close>(close)(display);
    }
    true
}

#[cfg(test)]
mod tests {
    use super::is_wsl;

    #[test]
    fn wsl_is_recognised() {
        assert!(is_wsl("6.6.87.2-microsoft-standard-WSL2\n", false));
        assert!(is_wsl("4.4.0-19041-Microsoft\n", false));
        assert!(is_wsl("6.12.0-custom\n", true));
        assert!(!is_wsl("6.8.0-51-generic\n", false));
        assert!(!is_wsl("6.12.47+rpt-rpi-v8\n", false));
    }
}
