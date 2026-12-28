//! Keeps the app light on slow PCs. The programs beside it carry the radio's audio (DAX, WSJT-X),
//! and lost audio spoils what they decode: draw only when something changes, and let them go first
//! when the processor is busy.

use eframe::egui;
use std::time::Duration;

/// How long the power bar's peak mark stays before it falls.
pub const PEAK_HOLD: Duration = Duration::from_millis(1500);
/// Between pictures while the peak mark falls.
const FALL: Duration = Duration::from_millis(33);

/// Repaint once `t` has passed, not before. egui takes one frame time off every delay, so a plain
/// request_repaint_after for a clock edge wakes early, asks again with next to nothing left, and
/// draws without pause until the edge.
pub fn repaint_in(ctx: &egui::Context, t: Duration) {
    let frame = Duration::try_from_secs_f32(ctx.input(|i| i.predicted_dt)).unwrap_or_default();
    ctx.request_repaint_after(t + frame);
}

/// From `ms` within the second to just after the next half second, when the chips blink.
pub fn to_next_half_second(ms: u32) -> Duration {
    Duration::from_millis((500 - ms % 500) as u64 + 5)
}

/// When the peak mark next moves: at the end of its hold, then step by step until it is down at
/// the present power. While transmitting the power is nearly always a little under its peak.
pub fn peak_repaint(peak: f32, power: f32, held: Duration) -> Option<Duration> {
    (peak > power).then(|| PEAK_HOLD.saturating_sub(held).max(FALL))
}

/// Windows: run below the normal priority, so drawing never holds up other programs' audio.
pub fn yield_to_radio_programs() {
    #[cfg(windows)]
    unsafe {
        use windows_sys::Win32::System::Threading::{GetCurrentProcess, SetPriorityClass, BELOW_NORMAL_PRIORITY_CLASS};
        SetPriorityClass(GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS);
    }
}

/// Windows: back to a normal program's priority for the calling thread (the highest thread
/// priority in a below-normal process is a normal thread's in a normal one). For the threads that
/// talk to the amp, whose key and power-on timing must not wait for other programs.
pub fn keep_this_thread_prompt() {
    #[cfg(windows)]
    unsafe {
        use windows_sys::Win32::System::Threading::{GetCurrentThread, SetThreadPriority, THREAD_PRIORITY_HIGHEST};
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);
    }
}

/// The same for another thread.
pub fn keep_prompt<T>(thread: &std::thread::JoinHandle<T>) {
    #[cfg(windows)]
    unsafe {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::System::Threading::{SetThreadPriority, THREAD_PRIORITY_HIGHEST};
        SetThreadPriority(thread.as_raw_handle(), THREAD_PRIORITY_HIGHEST);
    }
    #[cfg(not(windows))]
    let _ = thread;
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Draws a chip that blinks each half second for 3 s of simulated time and counts the pictures.
    fn pictures(ask: impl Fn(&egui::Context, Duration)) -> u32 {
        let ctx = egui::Context::default();
        let (mut us, mut n) = (0u64, 0);
        while us < 3_000_000 {
            let input = egui::RawInput { time: Some(us as f64 / 1e6), ..Default::default() };
            let out = ctx.run(input, |ctx| ask(ctx, to_next_half_second((us / 1000 % 1000) as u32)));
            let wait = out.viewport_output[&egui::ViewportId::ROOT].repaint_delay;
            us += (wait.as_micros() as u64).max(2_000); // a picture takes 2 ms
            n += 1;
        }
        n
    }

    #[test]
    fn a_blink_takes_one_picture() {
        let plain = pictures(|c, t| c.request_repaint_after(t));
        let ours = pictures(repaint_in);
        assert!(ours <= 9, "{ours} pictures for 6 blinks");
        assert!(plain > 2 * ours, "egui no longer wakes early ({plain} against {ours}): repaint_in can go");
    }

    #[test]
    fn the_peak_mark_draws_only_when_it_moves() {
        let ms = Duration::from_millis;
        assert_eq!(peak_repaint(500.0, 500.0, ms(0)), None);
        assert_eq!(peak_repaint(500.0, 498.0, ms(200)), Some(ms(1300)));
        assert_eq!(peak_repaint(500.0, 498.0, ms(1490)), Some(FALL));
        assert_eq!(peak_repaint(480.0, 0.0, ms(1600)), Some(FALL));
    }
}
