//! Checks at start-up that text really appears, because a user's Windows app drew every panel and
//! key but no text at all. Two things can cause that: a system font whose letters are empty, and a
//! graphics driver that loses the letters. Fonts are checked before use; each graphics adapter
//! draws a line of text off screen, which is read back, and the first one that shows it is used.
//! Without such a Vulkan or DirectX 12 driver, egui's plain OpenGL drawing is used, which asks much
//! less of an old card's driver than wgpu's.

use ab_glyph::Font as _;
use eframe::egui::{self, Color32};
use eframe::egui_wgpu::{self, wgpu};
use std::sync::mpsc;
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Whether the font file can be read and its letters have a shape.
pub fn font_ok(data: &[u8]) -> bool {
    ab_glyph::FontRef::try_from_slice(data).is_ok_and(|f| {
        "AOPSWaens0123".chars().all(|c| {
            let id = f.glyph_id(c);
            id.0 != 0 && f.outline(id).is_some_and(|o| !o.curves.is_empty())
        })
    })
}

/// The order wgpu itself uses for "high performance", so that a PC without the problem keeps the
/// adapter it always had.
fn rank(t: wgpu::DeviceType) -> u8 {
    match t {
        wgpu::DeviceType::DiscreteGpu => 1,
        wgpu::DeviceType::IntegratedGpu => 2,
        wgpu::DeviceType::Other => 3,
        wgpu::DeviceType::VirtualGpu => 4,
        wgpu::DeviceType::Cpu => 5,
    }
}

fn describe(a: &wgpu::Adapter) -> String {
    let i = a.get_info();
    format!("{} ({:?}, {:?}, driver {} {})", i.name, i.backend, i.device_type, i.driver, i.driver_info)
}

/// How to draw the window.
#[derive(Debug, PartialEq)]
pub enum Choice {
    /// wgpu, on this adapter if one was named.
    Wgpu(Option<Id>),
    /// egui's plain OpenGL: the graphics card has no Vulkan or DirectX 12 driver that shows text.
    PlainOpenGl,
}

type Id = (wgpu::Backend, String);

fn id(a: &wgpu::Adapter) -> Id {
    let i = a.get_info();
    (i.backend, i.name)
}

fn sorted(all: &[wgpu::Adapter]) -> Vec<&wgpu::Adapter> {
    let mut list: Vec<_> = all.iter().collect();
    list.sort_by_key(|a| rank(a.get_info().device_type));
    list
}

/// Finds the first Vulkan or DirectX 12 driver of a graphics card, in the usual order, that shows
/// text. wgpu's OpenGL is left out: with a 2026 AMD driver its window stayed blank although it drew
/// correctly off screen, which this check can't notice. It is used only when WGPU_BACKEND names
/// drivers. Drawing with the processor is not chosen over OpenGL: it kept several cores busy.
pub fn choose() -> Choice {
    let setup = egui_wgpu::WgpuSetupCreateNew::default();
    let inst = wgpu::Instance::new(&setup.instance_descriptor);
    let all = inst.enumerate_adapters(setup.instance_descriptor.backends);
    choose_from(&all, wgpu::Backends::from_env().is_some(), shows_text)
}

fn choose_from(all: &[wgpu::Adapter], by_hand: bool, check: impl Fn(&wgpu::Adapter) -> Result<(), String>) -> Choice {
    let mut has_opengl = false;
    for a in sorted(all) {
        let i = a.get_info();
        if i.device_type == wgpu::DeviceType::Cpu {
            continue;
        }
        if i.backend == wgpu::Backend::Gl && !by_hand {
            has_opengl = true;
            continue;
        }
        let t = Instant::now();
        match check(a) {
            Ok(()) => {
                spe_core::log!("graphics check: text OK on {} in {} ms", describe(a), t.elapsed().as_millis());
                return Choice::Wgpu(Some(id(a)));
            }
            Err(e) => spe_core::log!("graphics check: {e} on {}", describe(a)),
        }
    }
    if has_opengl {
        spe_core::log!("graphics check: no Vulkan or DirectX 12 driver to use, using plain OpenGL");
        return Choice::PlainOpenGl;
    }
    Choice::Wgpu(None)
}

/// The chosen adapter if the window can use it, else the usual first one. `software`: only
/// adapters that draw with the processor (on Windows, Microsoft's DirectX one).
pub fn pick_adapter(
    all: &[wgpu::Adapter],
    surface: Option<&wgpu::Surface<'_>>,
    want: Option<&Id>,
    software: bool,
) -> Result<wgpu::Adapter, String> {
    let list: Vec<_> = sorted(all)
        .into_iter()
        .filter(|a| surface.is_none_or(|s| a.is_surface_supported(s)))
        .filter(|a| !software || a.get_info().device_type == wgpu::DeviceType::Cpu)
        .collect();
    let a = list.iter().find(|a| want.is_some_and(|w| *w == id(a))).or(list.first());
    a.map(|a| (*a).clone()).ok_or_else(|| "no usable graphics adapter".into())
}

const W: u32 = 256; // 256 * 4 bytes: a row length that needs no padding when read back
const H: u32 = 32;

/// Draws a line of text the way the window does (same renderer, same size of letter texture), and
/// looks for it in the picture.
fn shows_text(adapter: &wgpu::Adapter) -> Result<(), String> {
    let setup = egui_wgpu::WgpuSetupCreateNew::default();
    let (device, queue) = pollster::block_on(adapter.request_device(&(*setup.device_descriptor)(adapter)))
        .map_err(|e| format!("no device ({e})"))?;
    // Without a handler, a graphics error ends the program.
    let (err_tx, err_rx) = mpsc::channel();
    device.on_uncaptured_error(Arc::new(move |e: wgpu::Error| {
        let _ = err_tx.send(e.to_string());
    }));

    let ctx = egui::Context::default();
    let input = egui::RawInput {
        screen_rect: Some(egui::Rect::from_min_size(egui::Pos2::ZERO, egui::vec2(W as f32, H as f32))),
        max_texture_side: Some(device.limits().max_texture_dimension_2d as usize),
        ..Default::default()
    };
    let mut letters = Vec::new();
    let out = ctx.run(input, |ctx| {
        let p = ctx.layer_painter(egui::LayerId::background());
        p.rect_filled(ctx.screen_rect(), 0.0, Color32::BLACK);
        let at = egui::pos2(4.0, 4.0);
        let line = p.layout_no_wrap("OUTPUT SWR 0123456789".into(), egui::FontId::proportional(14.0), Color32::WHITE);
        letters = line.rows.iter().flat_map(|r| {
            let origin = at + r.pos.to_vec2();
            r.glyphs.iter().filter(|g| g.chr != ' ').map(move |g| g.logical_rect().translate(origin.to_vec2()))
        }).collect();
        p.galley(at, line, Color32::WHITE);
    });
    let jobs = ctx.tessellate(out.shapes, 1.0);
    let screen = egui_wgpu::ScreenDescriptor { size_in_pixels: [W, H], pixels_per_point: 1.0 };

    let format = wgpu::TextureFormat::Rgba8Unorm;
    let mut renderer = egui_wgpu::Renderer::new(&device, format, Default::default());
    for (id, delta) in &out.textures_delta.set {
        renderer.update_texture(&device, &queue, *id, delta);
    }
    let size = wgpu::Extent3d { width: W, height: H, depth_or_array_layers: 1 };
    let target = device.create_texture(&wgpu::TextureDescriptor {
        label: Some("text check"),
        size,
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::COPY_SRC,
        view_formats: &[],
    });
    let buf = device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("text check"),
        size: u64::from(W * H * 4),
        usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
        mapped_at_creation: false,
    });
    let mut enc = device.create_command_encoder(&Default::default());
    let user = renderer.update_buffers(&device, &queue, &mut enc, &jobs, &screen);
    {
        let view = target.create_view(&Default::default());
        let pass = enc.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("text check"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: &view,
                resolve_target: None,
                ops: wgpu::Operations { load: wgpu::LoadOp::Clear(wgpu::Color::BLACK), store: wgpu::StoreOp::Store },
                depth_slice: None,
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
        });
        renderer.render(&mut pass.forget_lifetime(), &jobs, &screen);
    }
    enc.copy_texture_to_buffer(
        target.as_image_copy(),
        wgpu::TexelCopyBufferInfo {
            buffer: &buf,
            layout: wgpu::TexelCopyBufferLayout { offset: 0, bytes_per_row: Some(W * 4), rows_per_image: None },
        },
        size,
    );
    queue.submit(user.into_iter().chain([enc.finish()]));

    let (tx, rx) = mpsc::channel();
    buf.slice(..).map_async(wgpu::MapMode::Read, move |r| {
        let _ = tx.send(r.is_ok());
    });
    let polled = device.poll(wgpu::PollType::Wait { submission_index: None, timeout: Some(Duration::from_secs(3)) });
    if let Ok(e) = err_rx.try_recv() {
        return Err(format!("graphics error ({e})"));
    }
    if polled.is_err() || rx.try_recv() != Ok(true) {
        return Err("no picture".into());
    }
    let px = buf.slice(..).get_mapped_range();
    let lit = |x: u32, y: u32| px[((y * W + x) * 4) as usize] > 100;
    // Every letter must be there (some drivers lose only a few), and be a letter, not a white box.
    let missing = letters.iter().filter(|r| {
        let (x0, x1) = (r.left() as u32, (r.right().ceil() as u32).min(W));
        let (y0, y1) = (r.top() as u32, (r.bottom().ceil() as u32).min(H));
        let n = (y0..y1).flat_map(|y| (x0..x1).map(move |x| (x, y))).filter(|&(x, y)| lit(x, y)).count();
        n < 3 || n as u32 > (x1 - x0) * (y1 - y0) * 3 / 4
    }).count();
    if missing == 0 && !letters.is_empty() {
        Ok(())
    } else {
        Err(format!("{missing} of {} letters missing", letters.len()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unreadable_font_is_refused() {
        assert!(!font_ok(b""));
        assert!(!font_ok(&[0; 4096]));
    }

    #[test]
    fn egui_font_is_accepted() {
        let d = egui::FontDefinitions::default();
        assert!(font_ok(&d.font_data["Ubuntu-Light"].font));
    }

    /// Needs a graphics driver (a software one will do), so it passes silently without one.
    #[test]
    fn working_adapter_shows_text() {
        let inst = wgpu::Instance::new(&wgpu::InstanceDescriptor { backends: wgpu::Backends::VULKAN, ..Default::default() });
        for a in inst.enumerate_adapters(wgpu::Backends::VULKAN) {
            assert_eq!(shows_text(&a), Ok(()), "{}", describe(&a));
        }
    }
}
