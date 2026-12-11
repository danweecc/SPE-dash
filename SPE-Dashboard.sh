#!/bin/bash
# Mac: for launchers that run a .sh script and stop it at the end of a session. Opens the SPE
# dashboard and keeps running while it is open; stopping this script (or its launcher
# exiting) closes the dashboard, and closing the dashboard ends this script.
# All the work is in SPE-Dashboard.command. This file is kept tiny and should never need to
# change, so the executable flag you give it once (chmod +x) stays: Dropbox drops that flag
# only when a file is updated.
exec /bin/bash "$(cd "$(dirname "$0")" && pwd)/SPE-Dashboard.command" --session "$@"
