#!/bin/bash
# Starter for programs that can't open a .app directly (their file picker shows apps as
# folders, e.g. ExpertSDR3): point them at this file,
#   /Applications/SPE Dash.app/Contents/Resources/spe-dash.sh
# exec makes this the dashboard itself, so when the program stops it, the dashboard closes.
exec "$(cd "$(dirname "$0")/../MacOS" && pwd)/spe-dash" "$@"
