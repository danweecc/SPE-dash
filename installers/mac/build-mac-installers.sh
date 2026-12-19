#!/bin/bash
# Builds the Mac installers into dist/ (run on a Mac; works on Apple silicon and Intel):
#   spe-server-<version>.pkg  the server, started at boot by launchd (settings in
#                             /Library/Application Support/SPE Dashboard/config.json)
#   SPE-Dash-<version>.dmg    the native app: drag "SPE Dash" to Applications
# Both programs are universal (Apple silicon + Intel). They are not notarized: the first time,
# right-click > Open (or System Settings > Privacy & Security > Open Anyway).
# Needs Apple's command line tools (xcode-select --install) and Rust (https://rustup.rs).
# Run in Terminal:  bash /path/to/SPE-dash/installers/mac/build-mac-installers.sh
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HERE="$ROOT/installers/mac"
DIST="$ROOT/dist"
export PATH="$HOME/.cargo/bin:$PATH"
# Keep local paths (home folder, user name) out of the binaries' panic messages.
# The project folder too: the shared core/ crate is built from its full path.
export RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$HOME=~ --remap-path-prefix=$ROOT=spe-dash"
export CARGO_TARGET_DIR="$HOME/Library/Caches/spe-dash-installers-target"
# No "._" metadata files in the packages (Dropbox adds extended attributes to the sources).
export COPYFILE_DISABLE=1
xcode-select -p >/dev/null 2>&1 || { echo "Run:  xcode-select --install   then run this again."; exit 1; }
command -v cargo >/dev/null || { echo "Install Rust (https://rustup.rs), then run this again."; exit 1; }
rustup target add aarch64-apple-darwin x86_64-apple-darwin >/dev/null

ver() { sed -n 's/^version = "\(.*\)"/\1/p' "$1/Cargo.toml" | head -1; }
SV="$(ver "$ROOT/server")"
CV="$(ver "$ROOT/client")"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$DIST"

# Universal binary from the two architectures.
universal() { # crate-dir binary-name output
  for t in aarch64-apple-darwin x86_64-apple-darwin; do
    (cd "$1" && MACOSX_DEPLOYMENT_TARGET=10.15 cargo build --release --target $t)
  done
  lipo -create -output "$3" \
    "$CARGO_TARGET_DIR/aarch64-apple-darwin/release/$2" "$CARGO_TARGET_DIR/x86_64-apple-darwin/release/$2"
}

# ---------- server .pkg ----------
P="$STAGE/server-root"
mkdir -p "$P/usr/local/bin" "$P/Library/LaunchDaemons"
universal "$ROOT/server" spe-server "$P/usr/local/bin/spe-server"
install -m755 "$HERE/spe-server-uninstall" "$P/usr/local/bin/spe-server-uninstall"
install -m644 "$HERE/local.spe-server.plist" "$P/Library/LaunchDaemons/local.spe-server.plist"
codesign --force --sign - "$P/usr/local/bin/spe-server"
mkdir -p "$STAGE/scripts"
install -m755 "$HERE/preinstall" "$STAGE/scripts/preinstall"
install -m755 "$HERE/postinstall" "$STAGE/scripts/postinstall"
xattr -cr "$P" "$STAGE/scripts"
pkgbuild --root "$P" --scripts "$STAGE/scripts" --identifier local.spe-server --version "$SV" \
  --install-location / "$STAGE/raw.pkg"
# macOS tags new files with com.apple.provenance, which xattr -c can't remove, and pkgbuild
# writes every xattr into the payload as a "._" file. Rebuild the payload without them
# (root:wheel, like pkgbuild), the scripts archive and the file list, then flatten it again.
X="$STAGE/pkg-x"
mkdir -p "$X" && (cd "$X" && xar -xf "$STAGE/raw.pkg")
(cd "$P" && find . | cpio -o --format odc -R 0:0 2>/dev/null) | gzip -9 > "$X/Payload"
(cd "$STAGE/scripts" && find . | cpio -o --format odc 2>/dev/null) | gzip -9 > "$X/Scripts"
lsbom "$X/Bom" | grep -v '/\._' > "$STAGE/bom.txt"
rm -f "$X/Bom"; mkbom -i "$STAGE/bom.txt" "$X/Bom"
N=$(wc -l < "$STAGE/bom.txt" | tr -d ' ')
sed -i '' "s/numberOfFiles=\"[0-9]*\"/numberOfFiles=\"$N\"/" "$X/PackageInfo"
for a in Payload Scripts; do
  if gunzip -dc < "$X/$a" | cpio -it 2>/dev/null | grep -q '/\._'; then
    echo "spe-server pkg $a still has ._ files"; exit 1
  fi
done
rm -f "$DIST/spe-server-$SV.pkg"
# --distribution: keep only names, modes and data, not the builder's user name as file owner.
(cd "$X" && xar -cf "$DIST/spe-server-$SV.pkg" --compression none --distribution PackageInfo Bom Payload Scripts)

# ---------- app .dmg ----------
APP="$STAGE/dmg/SPE Dash.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
universal "$ROOT/client" spe-dash "$APP/Contents/MacOS/spe-dash"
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
  <key>CFBundleShortVersionString</key><string>$CV</string>
  <key>CFBundleVersion</key><string>$CV</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>10.15</string>
</dict>
</plist>
EOF
# PkgInfo: what older file pickers (e.g. ExpertSDR3's) check to show a .app as an app, not a folder.
printf 'APPL????' > "$APP/Contents/PkgInfo"
# Starter script for programs that can only run a script, not a .app (e.g. ExpertSDR3).
install -m755 "$HERE/spe-dash.sh" "$APP/Contents/Resources/spe-dash.sh"
SET="$STAGE/icon.iconset"; mkdir -p "$SET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$ROOT/public/icon-512.png" --out "$SET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2)); [[ $d -le 512 ]] && sips -z $d $d "$ROOT/public/icon-512.png" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$SET" -o "$APP/Contents/Resources/icon.icns"
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
ln -s /Applications "$STAGE/dmg/Applications"
rm -f "$DIST/SPE-Dash-$CV.dmg"
hdiutil create -volname "SPE Dash $CV" -srcfolder "$STAGE/dmg" -format UDZO -ov "$DIST/SPE-Dash-$CV.dmg" >/dev/null

ls -l "$DIST/spe-server-$SV.pkg" "$DIST/SPE-Dash-$CV.dmg"
