#!/bin/bash
# One-time setup of an Ubuntu 24.04 machine (or WSL) for building the Linux packages:
# Rust with the PC (x86_64) and Raspberry Pi (arm64) targets, Zig as the cross-linker
# (builds that also run on older systems), and the sound library for both CPUs.
# Run:  bash installers/linux/setup-build-tools.sh
set -e

# arm64 packages come from ports.ubuntu.com; pin the existing sources to amd64.
if ! dpkg --print-foreign-architectures | grep -q arm64; then
  sudo dpkg --add-architecture arm64
  sudo sed -i '/^Types: deb/a Architectures: amd64' /etc/apt/sources.list.d/ubuntu.sources
  sudo tee /etc/apt/sources.list.d/ubuntu-ports.sources >/dev/null <<'EOF'
Types: deb
URIs: http://ports.ubuntu.com/ubuntu-ports/
Suites: noble noble-updates noble-security
Components: main universe restricted multiverse
Architectures: arm64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
EOF
fi
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  build-essential pkg-config curl dpkg-dev python3-pip \
  libasound2-dev libasound2-dev:arm64

if ! command -v cargo >/dev/null && [ ! -x "$HOME/.cargo/bin/cargo" ]; then
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
fi
. "$HOME/.cargo/env"
rustup target add x86_64-unknown-linux-gnu aarch64-unknown-linux-gnu \
  x86_64-unknown-linux-musl aarch64-unknown-linux-musl

# Zig (from PyPI) and cargo-zigbuild: link against an older glibc so the app also runs on
# Raspberry Pi OS / Debian 12 / Ubuntu 22.04, and cross-link for arm64.
pip3 install --user --break-system-packages ziglang
cargo install --locked cargo-zigbuild
echo "Build tools ready."
