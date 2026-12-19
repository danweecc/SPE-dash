//! Keep a window fully on screen when it opens. A saved position can be off screen after a
//! monitor was unplugged or the layout changed (two monitors down to one, for example).
//! Windows: moved into the work area (screen minus taskbar) of the nearest monitor. Other
//! systems keep windows reachable themselves, so nothing is done there.

use eframe::egui;

/// Check the window `ctx` belongs to (call it in that viewport) and move it if any part of it
/// is outside the nearest monitor's work area. Returns true once the check could be made.
pub fn fit(ctx: &egui::Context) -> bool {
    // Window rects are in egui points, which include the app size (zoom), so convert with it.
    let (Some(r), ppp) = (ctx.input(|i| i.viewport().outer_rect), ctx.pixels_per_point()) else { return false };
    if let Some(pos) = place(r, ppp) {
        ctx.send_viewport_cmd(egui::ViewportCommand::OuterPosition(pos));
    }
    true
}

#[cfg(windows)]
fn place(r: egui::Rect, ppp: f32) -> Option<egui::Pos2> {
    use windows_sys::Win32::Foundation::RECT;
    use windows_sys::Win32::Graphics::Gdi::{GetMonitorInfoW, MonitorFromRect, MONITORINFO, MONITOR_DEFAULTTONEAREST};
    let px = |v: f32| (v * ppp).round() as i32;
    let rect = RECT { left: px(r.min.x), top: px(r.min.y), right: px(r.max.x), bottom: px(r.max.y) };
    let mut info: MONITORINFO = unsafe { std::mem::zeroed() };
    info.cbSize = std::mem::size_of::<MONITORINFO>() as u32;
    // SAFETY: plain Win32 calls on stack values; the monitor handle needs no release.
    let ok = unsafe {
        let mon = MonitorFromRect(&rect, MONITOR_DEFAULTTONEAREST);
        !mon.is_null() && GetMonitorInfoW(mon, &mut info) != 0
    };
    if !ok {
        return None;
    }
    let w = info.rcWork;
    let (ww, wh) = (rect.right - rect.left, rect.bottom - rect.top);
    // Larger than the work area: line up with its top left corner (the title bar stays reachable).
    let x = rect.left.min(w.right - ww).max(w.left);
    let y = rect.top.min(w.bottom - wh).max(w.top);
    if (x, y) == (rect.left, rect.top) {
        return None;
    }
    Some(egui::pos2(x as f32 / ppp, y as f32 / ppp))
}

#[cfg(not(windows))]
fn place(_r: egui::Rect, _ppp: f32) -> Option<egui::Pos2> {
    None
}
