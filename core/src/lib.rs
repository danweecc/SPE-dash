//! The SPE Expert amplifier serial link: settings, both serial protocols, and the request loop
//! that owns the port and turns it into status messages. Shared by spe-server (which serves the
//! messages to dashboards) and the SPE Dash app (local mode: the app opens the port itself).

pub mod amp;
pub mod config;
pub mod d2xx;
pub mod logging;
pub mod lab;
pub mod menu;
pub mod ports;
pub mod proto1k;
pub mod protocol;
pub mod simamp;

pub use serialport;
pub use tokio::sync::{broadcast, oneshot};
