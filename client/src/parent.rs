//! Closes the dashboard together with the program that started it (SDR Console, the Mac
//! launcher), like SPE-Dashboard.exe did for Chrome.
//!
//! Windows: followed only if the parent shows a window of its own within 10 s (SDR Console
//! does; a cmd/PowerShell prompt or Explorer is ignored). The dashboard closes when the parent
//! exits or has had no visible window for 1 s (SDR Console's process lingers ~30 s after its
//! window closes).
//! macOS: closes when the parent process exits.
//! Either way, a parent that exits within 3 s just launched us and left: not followed.

use eframe::egui;
use std::time::{Duration, Instant};

pub fn watch(ctx: egui::Context) {
    std::thread::spawn(move || {
        if follow(&ctx) {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            ctx.request_repaint();
        }
    });
}

#[cfg(windows)]
fn follow(_ctx: &egui::Context) -> bool {
    use windows::*;
    let Some((ppid, name)) = parent_of(std::process::id()) else { return false };
    if name.eq_ignore_ascii_case("explorer.exe") {
        return false;
    }
    let Some(h) = open(ppid) else { return false };
    let t0 = Instant::now();
    let (mut had_window, mut gone_ticks) = (false, 0);
    loop {
        std::thread::sleep(Duration::from_millis(500));
        let alive = !exited(h);
        if !alive {
            // A parent that never showed a window (a launcher that started us and left) isn't followed.
            return had_window;
        }
        if visible_windows(ppid) > 0 {
            had_window = true;
            gone_ticks = 0;
        } else if had_window {
            gone_ticks += 1;
            if gone_ticks >= 2 {
                return true;
            }
        } else if t0.elapsed() > Duration::from_secs(10) {
            return false; // parent never showed a window: not a program to follow
        }
    }
}

#[cfg(windows)]
mod windows {
    use windows_sys::Win32::Foundation::{CloseHandle, BOOL, HANDLE, HWND, LPARAM, WAIT_OBJECT_0};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W, TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::Threading::{OpenProcess, WaitForSingleObject};
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumWindows, GetWindow, GetWindowThreadProcessId, IsWindowVisible, GW_OWNER,
    };

    const SYNCHRONIZE: u32 = 0x0010_0000;

    pub fn parent_of(pid: u32) -> Option<(u32, String)> {
        unsafe {
            let snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if snap as isize == -1 {
                return None;
            }
            let mut e: PROCESSENTRY32W = std::mem::zeroed();
            e.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
            let mut ppid = None;
            let mut ok = Process32FirstW(snap, &mut e);
            while ok != 0 {
                if e.th32ProcessID == pid {
                    ppid = Some(e.th32ParentProcessID);
                }
                ok = Process32NextW(snap, &mut e);
            }
            let ppid = ppid?;
            let mut name = None;
            ok = Process32FirstW(snap, &mut e);
            while ok != 0 {
                if e.th32ProcessID == ppid {
                    let n = e.szExeFile.iter().position(|&c| c == 0).unwrap_or(e.szExeFile.len());
                    name = Some(String::from_utf16_lossy(&e.szExeFile[..n]));
                }
                ok = Process32NextW(snap, &mut e);
            }
            CloseHandle(snap);
            Some((ppid, name?))
        }
    }

    pub fn open(pid: u32) -> Option<HANDLE> {
        let h = unsafe { OpenProcess(SYNCHRONIZE, 0, pid) };
        (!h.is_null()).then_some(h)
    }

    pub fn exited(h: HANDLE) -> bool {
        unsafe { WaitForSingleObject(h, 0) == WAIT_OBJECT_0 }
    }

    struct Count {
        pid: u32,
        n: u32,
    }

    unsafe extern "system" fn cb(hwnd: HWND, lp: LPARAM) -> BOOL {
        let c = &mut *(lp as *mut Count);
        let mut pid = 0u32;
        GetWindowThreadProcessId(hwnd, &mut pid);
        if pid == c.pid && IsWindowVisible(hwnd) != 0 && GetWindow(hwnd, GW_OWNER).is_null() {
            c.n += 1;
        }
        1
    }

    /// Visible, unowned top-level windows of a process.
    pub fn visible_windows(pid: u32) -> u32 {
        let mut c = Count { pid, n: 0 };
        unsafe { EnumWindows(Some(cb), &mut c as *mut Count as LPARAM) };
        c.n
    }
}

#[cfg(unix)]
fn follow(_ctx: &egui::Context) -> bool {
    let ppid = unsafe { libc::getppid() };
    if ppid <= 1 {
        return false; // started by launchd (Finder, Dock, `open`): nothing to follow
    }
    let t0 = Instant::now();
    loop {
        std::thread::sleep(Duration::from_millis(500));
        if unsafe { libc::getppid() } != ppid {
            return t0.elapsed() > Duration::from_secs(3);
        }
    }
}

#[cfg(not(any(windows, unix)))]
fn follow(_ctx: &egui::Context) -> bool {
    false
}
