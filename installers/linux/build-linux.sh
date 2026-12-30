#!/bin/bash
# Builds the Linux packages into dist/: the server and the app, each for PCs (amd64) and
# Raspberry Pi (arm64, 64-bit Raspberry Pi OS). The file names say which is which, so users
# don't mix them up (the package names inside stay spe-server / spe-dash, so upgrades work):
#   spe-server_<version>_linux-pc_amd64.deb       background service (systemd), settings in /var/lib/spe-server
#   spe-server_<version>_raspberry-pi_arm64.deb
#   spe-dash_<version>_linux-pc_amd64.deb         the native dashboard app, in the applications menu
#   spe-dash_<version>_raspberry-pi_arm64.deb
# The server is fully static (runs on any distribution); the app needs glibc 2.31 or newer
# (Ubuntu 20.04+, Debian 11+, Raspberry Pi OS bullseye/bookworm).
# Needs the tools from setup-build-tools.sh. Run on Ubuntu or WSL:
#   bash installers/linux/build-linux.sh
set -e
. "$HOME/.cargo/env"
# Keep local paths (home folder, user name) out of the binaries' panic messages.
export PATH="$HOME/.local/bin:$PATH"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# The project folder too (under WSL it is outside $HOME): the shared core/ crate is built from its full path.
export RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$HOME=~ --remap-path-prefix=$ROOT=spe-dash"
DIST="$ROOT/dist"
# Build folder outside Dropbox (and on the Linux file system: much faster under WSL).
export CARGO_TARGET_DIR="$HOME/.cache/spe-dash-linux-target"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$DIST"

ver() { sed -n 's/^version = "\(.*\)"/\1/p' "$1/Cargo.toml" | head -1; }
SV="$(ver "$ROOT/server")"
CV="$(ver "$ROOT/client")"

for ARCH in amd64 arm64; do
  case $ARCH in
    amd64) RT=x86_64; LIBDIR=/usr/lib/x86_64-linux-gnu; FOR=linux-pc; LABEL='Linux PC, Intel/AMD 64-bit' ;;
    arm64) RT=aarch64; LIBDIR=/usr/lib/aarch64-linux-gnu; FOR=raspberry-pi; LABEL='Raspberry Pi, 64-bit OS' ;;
  esac

  # ---------- server: static (musl), no system libraries ----------
  (cd "$ROOT/server" && cargo zigbuild --release --target "$RT-unknown-linux-musl")
  P="$STAGE/spe-server-$ARCH"
  install -Dm755 "$CARGO_TARGET_DIR/$RT-unknown-linux-musl/release/spe-server" "$P/usr/bin/spe-server"
  install -Dm644 "$ROOT/installers/linux/spe-server.service" "$P/lib/systemd/system/spe-server.service"
  mkdir -p "$P/DEBIAN"
  cat > "$P/DEBIAN/control" <<EOF
Package: spe-server
Version: $SV
Architecture: $ARCH
Maintainer: SPE Dashboard <nobody@localhost>
Section: hamradio
Priority: optional
Description: SPE Expert amplifier dashboard server ($LABEL)
 Polls the amplifier over its serial port and serves the dashboard (web page,
 WebSocket and HTTP API) on port 8080. Runs as the spe-server systemd service;
 settings in /var/lib/spe-server/config.json.
EOF
  install -m755 "$ROOT/installers/linux/server-postinst" "$P/DEBIAN/postinst"
  install -m755 "$ROOT/installers/linux/server-prerm" "$P/DEBIAN/prerm"
  install -m755 "$ROOT/installers/linux/server-postrm" "$P/DEBIAN/postrm"
  dpkg-deb --root-owner-group -Zxz --build "$P" "$DIST/spe-server_${SV}_${FOR}_$ARCH.deb"

  # ---------- app: glibc 2.31+, ALSA for sound; X11/Wayland and GPU libraries load at run time ----------
  # The X11 ones are required: without libxkbcommon-x11 the app stops at start on X11.
  # Linked against this machine's libasound.so, which itself needs a newer glibc: allowed,
  # because at run time the target's own libasound (matching its glibc) is used.
  (cd "$ROOT/client" && \
    PKG_CONFIG_ALLOW_CROSS=1 PKG_CONFIG_PATH="$LIBDIR/pkgconfig" PKG_CONFIG_SYSROOT_DIR=/ \
    RUSTFLAGS="$RUSTFLAGS -C link-arg=-Wl,--allow-shlib-undefined" \
    cargo zigbuild --release --target "$RT-unknown-linux-gnu.2.31")
  P="$STAGE/spe-dash-$ARCH"
  install -Dm755 "$CARGO_TARGET_DIR/$RT-unknown-linux-gnu/release/spe-dash" "$P/usr/bin/spe-dash"
  install -Dm644 "$ROOT/installers/linux/spe-dash.desktop" "$P/usr/share/applications/spe-dash.desktop"
  install -Dm644 "$ROOT/public/icon-192.png" "$P/usr/share/icons/hicolor/192x192/apps/spe-dash.png"
  mkdir -p "$P/DEBIAN"
  cat > "$P/DEBIAN/control" <<EOF
Package: spe-dash
Version: $CV
Architecture: $ARCH
Maintainer: SPE Dashboard <nobody@localhost>
Section: hamradio
Priority: optional
Depends: libc6 (>= 2.31), libasound2 | libasound2t64, libx11-6, libx11-xcb1, libxcursor1, libxi6, libxkbcommon0, libxkbcommon-x11-0
Recommends: libegl1, libvulkan1, libwayland-client0, fonts-dejavu-core
Description: SPE Expert amplifier dashboard app ($LABEL)
 Shows the amplifier's status and keys from an SPE dashboard server
 (spe-server) on this machine or the network. Set the server under MENU > SERVER.
EOF
  dpkg-deb --root-owner-group -Zxz --build "$P" "$DIST/spe-dash_${CV}_${FOR}_$ARCH.deb"
done
ls -l "$DIST"/*.deb
