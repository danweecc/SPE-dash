#!/bin/bash
# Builds the native dashboard on a Mac into ~/Applications/SPE Dash.app.
# Run in Terminal:  bash /path/to/SPE-dash/client/build-mac.sh
# Needs Apple's command line tools (xcode-select --install) and Rust (https://rustup.rs).
# The build folder is kept outside Dropbox (~/Library/Caches/spe-dash-target, ~1 GB).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="$HOME/.cargo/bin:$PATH"
# Keep local paths (home folder, user name) out of the binaries' panic messages.
# The project folder too: the shared core/ crate is built from its full path.
export RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$HOME=~ --remap-path-prefix=$(dirname "$DIR")=spe-dash"
export CARGO_TARGET_DIR="$HOME/Library/Caches/spe-dash-target"

if ! xcode-select -p >/dev/null 2>&1; then
  echo "Apple's command line tools are missing. Run:  xcode-select --install   then run this again."
  exit 1
fi
if ! command -v cargo >/dev/null; then
  echo "Rust is missing. Install it with:"
  echo "  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y"
  echo "then run this again."
  exit 1
fi

cd "$DIR"
cargo build --release

APP="$HOME/Applications/SPE Dash.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$CARGO_TARGET_DIR/release/spe-dash" "$APP/Contents/MacOS/spe-dash"
chmod +x "$APP/Contents/MacOS/spe-dash"
VER="$(sed -n 's/^version = "\(.*\)"/\1/p' "$DIR/Cargo.toml" | head -1)"
cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>SPE Dash</string>
  <key>CFBundleDisplayName</key><string>SPE Expert Dashboard</string>
  <key>CFBundleIdentifier</key><string>local.spe-dash</string>
  <key>CFBundleExecutable</key><string>spe-dash</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>10.15</string>
</dict>
</plist>
EOF

# PkgInfo: what older file pickers (e.g. ExpertSDR3's) check to show a .app as an app, not a folder.
printf 'APPL????' > "$APP/Contents/PkgInfo"
# Starter script for programs that can only run a script, not a .app (e.g. ExpertSDR3).
install -m755 "$DIR/../installers/mac/spe-dash.sh" "$APP/Contents/Resources/spe-dash.sh"

PNG="$DIR/../public/icon-512.png"
if [[ -f "$PNG" ]]; then
  SET="$(mktemp -d)/icon.iconset"; mkdir -p "$SET"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$PNG" --out "$SET/icon_${s}x${s}.png" >/dev/null
    d=$((s * 2)); [[ $d -le 512 ]] && sips -z $d $d "$PNG" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/icon.icns" || echo "(icon not set)"
fi

codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || echo "(could not sign; the app may still run)"
touch "$APP"
echo "Built: $APP"
