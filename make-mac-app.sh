#!/bin/bash
# Builds "SPE Dashboard.app" in ~/Applications on a Mac. Run once, in Terminal (no chmod
# needed):   bash /path/to/SPE-dash/make-mac-app.sh
# Run it again if you move the SPE-dash folder.
#
# The app is the Mac counterpart of SPE-Dashboard.exe, for launchers that start an app and
# quit it at the end of a session:
#  - it opens the dashboard (via SPE-Dashboard.command, run through /bin/bash, so Dropbox
#    dropping the file's executable flag doesn't matter) and keeps running, with no Dock icon;
#  - quitting the app closes the dashboard; if the app is killed outright, a watcher
#    process closes the dashboard;
#  - closing the dashboard window quits the app.
# The app is built here, outside Dropbox, so Dropbox syncs can't break it.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
CMD="$DIR/SPE-Dashboard.command"
APP="$HOME/Applications/SPE Dashboard.app"
[[ -f "$CMD" ]] || { echo "SPE-Dashboard.command not found in $DIR"; exit 1; }
mkdir -p "$HOME/Applications"
rm -rf "$APP"

SRC="$(mktemp -t spe-dash).applescript"
cat > "$SRC" <<EOF
-- SPE Dashboard: opens the dashboard and stays open while it is shown. Built by make-mac-app.sh.
property cmdPath : "$CMD"
property seen : false
property startedAt : missing value

on run
	set seen to false
	set startedAt to current date
	set myPid to do shell script "echo \$PPID"
	do shell script "/bin/bash " & quoted form of cmdPath & " --watch " & myPid & " > /dev/null 2>&1"
end run

on idle
	-- Is the dashboard page still open? (Chrome itself keeps running after its window closes.)
	set n to 0
	try
		set n to (do shell script "/bin/bash " & quoted form of cmdPath & " --pages") as integer
	end try
	if n > 0 then
		set seen to true
	else if seen or ((current date) - startedAt) > 30 then
		quit
	end if
	return 1
end idle

on quit
	try
		do shell script "/bin/bash " & quoted form of cmdPath & " --close > /dev/null 2>&1"
	end try
	continue quit
end quit
EOF

osacompile -s -o "$APP" "$SRC"     # -s: stay-open applet
rm -f "$SRC"

# No Dock icon or menu bar (the dashboard window is what you see).
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$APP/Contents/Info.plist" 2>/dev/null ||
  /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$APP/Contents/Info.plist"

# Use the dashboard's icon.
PNG="$DIR/public/icon-512.png"
if [[ -f "$PNG" ]]; then
  SET="$(mktemp -d)/applet.iconset"; mkdir -p "$SET"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$PNG" --out "$SET/icon_${s}x${s}.png" >/dev/null
    d=$((s * 2)); [[ $d -le 512 ]] && sips -z $d $d "$PNG" --out "$SET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/applet.icns" || echo "(icon not set)"
fi

# The edits above invalidate the applet's signature; re-sign it locally (ad hoc).
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || echo "(could not re-sign; the app may still run)"
touch "$APP"
echo "Built: $APP"
echo "Point your launcher at it, or open it from ~/Applications."
