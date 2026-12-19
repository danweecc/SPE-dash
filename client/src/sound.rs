//! Synthesised audio cues, the same tones as the web page's sound.js. A dedicated thread owns
//! the audio output; cues are queued to it and mixed by the OS, so playing never blocks.

use std::sync::mpsc::{channel, Sender};

#[derive(Clone, Copy, Debug)]
pub enum Cue {
    Click,
    Warn,
    PowerOn,
    PowerOff,
    Standby,
    TuneDone,
    Alarm,
}

const SR: u32 = 44_100;

pub fn start() -> Sender<Cue> {
    let (tx, rx) = channel::<Cue>();
    std::thread::spawn(move || {
        // No audio device: drop cues quietly.
        let Ok((_stream, handle)) = rodio::OutputStream::try_default() else {
            for _ in rx {}
            return;
        };
        for cue in rx {
            let buf = rodio::buffer::SamplesBuffer::new(1, SR, render(cue));
            let _ = handle.play_raw(buf);
        }
    });
    tx
}

fn render(cue: Cue) -> Vec<f32> {
    let mut b = Vec::new();
    match cue {
        // Short tick: band change.
        Cue::Click => tone(&mut b, 1800.0, 0.0, 0.035, 0.12, false),
        // Two-tone pair: high SWR.
        Cue::Warn => {
            tone(&mut b, 1320.0, 0.0, 0.12, 0.18, false);
            tone(&mut b, 990.0, 0.16, 0.12, 0.18, false);
        }
        // Rising / falling three-note chimes: amp on / off.
        Cue::PowerOn => {
            for (i, f) in [523.0, 659.0, 784.0].into_iter().enumerate() {
                tone(&mut b, f, i as f32 * 0.11, 0.22, 0.2, true);
            }
        }
        Cue::PowerOff => {
            for (i, f) in [784.0, 659.0, 523.0].into_iter().enumerate() {
                tone(&mut b, f, i as f32 * 0.11, 0.22, 0.2, true);
            }
        }
        // Two bright rising notes: tune finished.
        Cue::TuneDone => {
            tone(&mut b, 784.0, 0.0, 0.16, 0.2, true);
            tone(&mut b, 1175.0, 0.13, 0.3, 0.2, true);
        }
        // Fast high-low siren, four times: the amp reported an alarm.
        Cue::Alarm => {
            for i in 0..4 {
                tone(&mut b, 1568.0, i as f32 * 0.24, 0.1, 0.2, false);
                tone(&mut b, 1047.0, i as f32 * 0.24 + 0.12, 0.1, 0.2, false);
            }
        }
        // Three quick beeps: the amp dropped out of OPERATE.
        Cue::Standby => {
            for i in 0..3 {
                tone(&mut b, 660.0, i as f32 * 0.15, 0.09, 0.18, false);
            }
        }
    }
    for s in &mut b {
        *s = s.clamp(-1.0, 1.0);
    }
    b
}

/// Adds one tone: 3 ms linear attack, then an exponential decay to silence at `dur`
/// (like the Web Audio envelope). Square wave unless `sine`.
fn tone(buf: &mut Vec<f32>, freq: f32, at: f32, dur: f32, gain: f32, sine: bool) {
    let start = (at * SR as f32) as usize;
    let n = (dur * SR as f32) as usize;
    let end = start + n + (0.02 * SR as f32) as usize;
    if buf.len() < end {
        buf.resize(end, 0.0);
    }
    let attack = 0.003;
    for i in 0..n {
        let t = i as f32 / SR as f32;
        let env = if t < attack {
            gain * t / attack
        } else {
            gain * (0.0001f32 / gain).powf((t - attack) / (dur - attack))
        };
        let ph = (freq * t).fract();
        let w = if sine {
            (ph * std::f32::consts::TAU).sin()
        } else if ph < 0.5 {
            1.0
        } else {
            -1.0
        };
        // A raw square is much louder than the browser's band-limited one: tame it.
        buf[start + i] += w * env * if sine { 1.0 } else { 0.6 };
    }
}
