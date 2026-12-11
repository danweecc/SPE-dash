#!/bin/sh
# Builds the dashboard server on macOS or Linux and copies it to ../spe-server.
# Needs Rust (https://rustup.rs). The web page (../public) is built in.
set -e
cd "$(dirname "$0")"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$HOME/.cache/spe-server-target}"
RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$HOME=~" cargo build --release
cp "$CARGO_TARGET_DIR/release/spe-server" ../spe-server
echo "Built $(cd .. && pwd)/spe-server"
