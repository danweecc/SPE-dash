#!/bin/bash
# Mac launcher for the native dashboard, for programs that can't start a .app (their file
# picker shows it as a folder). Uses SPE Dash.app from /Applications (the .dmg installer),
# else ~/Applications (client/build-mac.sh). Pointing the program straight at
#   /Applications/SPE Dash.app/Contents/MacOS/spe-dash
# works the same way.
# exec keeps this the same process, so a launcher that stops the script stops the dashboard.
for APP in "/Applications/SPE Dash.app" "$HOME/Applications/SPE Dash.app"; do
  [[ -x "$APP/Contents/MacOS/spe-dash" ]] && exec "$APP/Contents/MacOS/spe-dash" "$@"
done
echo "SPE Dash.app not found in /Applications or ~/Applications" >&2
exit 1
