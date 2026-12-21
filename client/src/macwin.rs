//! Mac: keep the window's picture in place while the window is being resized.
//!
//! wgpu draws into a Metal layer that follows the window's size. Its `contentsGravity` is
//! `resize` by default, so whenever the window's size changes before a new frame is drawn,
//! macOS stretches or squashes the last frame to the new size: the content looks compressed
//! for a moment during a resize. With `topLeft` the last frame stays as it was, pinned to the
//! top left corner, until the next one replaces it.

use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use objc2::runtime::AnyObject;
use objc2::{class, msg_send};

/// Set the gravity on the window's layers. Returns true once that could be done (the Metal
/// layer exists after the first frame), false to try again on a later frame.
pub fn pin_layer(frame: &eframe::Frame) -> bool {
    let Ok(handle) = frame.window_handle() else { return false };
    let RawWindowHandle::AppKit(h) = handle.as_raw() else { return true };
    let view = h.ns_view.as_ptr() as *mut AnyObject;
    unsafe {
        let root: *mut AnyObject = msg_send![view, layer];
        if root.is_null() {
            return false;
        }
        // kCAGravityTopLeft is the string "topLeft".
        let gravity: *mut AnyObject = msg_send![class!(NSString), stringWithUTF8String: c"topLeft".as_ptr()];
        let subs: *mut AnyObject = msg_send![root, sublayers];
        let n: usize = if subs.is_null() { 0 } else { msg_send![subs, count] };
        let mut found = false;
        for i in 0..n {
            let l: *mut AnyObject = msg_send![subs, objectAtIndex: i];
            let metal: bool = msg_send![l, isKindOfClass: class!(CAMetalLayer)];
            if metal {
                let _: () = msg_send![l, setContentsGravity: gravity];
                found = true;
            }
        }
        let metal: bool = msg_send![root, isKindOfClass: class!(CAMetalLayer)];
        if metal {
            let _: () = msg_send![root, setContentsGravity: gravity];
            found = true;
        }
        found
    }
}

/// True while the user is dragging an edge of the window, also when the mouse is held still.
pub fn live_resize(frame: &eframe::Frame) -> bool {
    let Ok(handle) = frame.window_handle() else { return false };
    let RawWindowHandle::AppKit(h) = handle.as_raw() else { return false };
    let view = h.ns_view.as_ptr() as *mut AnyObject;
    unsafe { msg_send![view, inLiveResize] }
}
