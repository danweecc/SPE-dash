#!/bin/bash
# Opens the SPE dashboard (on the server PC) on a Mac, like app.bat does on Windows: its own Chrome
# app window and profile, audio alerts without a click, and the window size/position you
# last left it at (the page saves it on the server per computer; read back here).
#
# Easiest: build the Mac app once with  bash /path/to/SPE-dash/make-mac-app.sh
# ("SPE Dashboard" in ~/Applications). The app runs this script through /bin/bash, so it
# doesn't need the "executable" flag, which Dropbox drops whenever the file is updated.
# To double-click this file itself instead, run  chmod +x <this file>  (again after updates).
#
#   SPE-Dashboard.command              open the dashboard
#   SPE-Dashboard.command --watch PID  open it, and close it when process PID ends
#                                      (used by the app, in case the app is killed)
#   SPE-Dashboard.command --session    for launchers that run a script and stop it at the end:
#                                      open the dashboard and keep running while it is open;
#                                      stopping or killing the script, or its launcher exiting,
#                                      closes the dashboard (SPE-Dashboard.sh runs this)
#   SPE-Dashboard.command --close      close the dashboard's Chrome
#   SPE-Dashboard.command --pages      print how many dashboard pages are open (0 = closed)

# Server address: first line of server-url.txt next to this script (not in git), else this Mac
URL="http://localhost:8080"
URLFILE="$(cd "$(dirname "$0")" && pwd)/server-url.txt"
[ -f "$URLFILE" ] && URL="$(head -n 1 "$URLFILE" | tr -d '\r' | xargs)"
SIZE="520,520"                     # first-time defaults (width,height)
POS=""                             # (left,top; empty = macOS decides)
# Local-only debugging port of the dashboard's Chrome, used to see whether its window is
# still open (on a Mac, Chrome keeps running after its last window closes).
DEVPORT=9345

PROFILE="$HOME/Library/Application Support/SPE-dash-chrome"

profile_pids() { pgrep -f -- "--user-data-dir=$PROFILE" ; }
main_pids() { for p in $(profile_pids); do ps -o command= -p "$p" | grep -q -- '--type=' || echo "$p"; done; }
close_chrome() {
  # Normal quit (SIGTERM) of the profile's Chrome, forced after 5 s.
  [[ -z "$(profile_pids)" ]] && return
  for p in $(main_pids); do kill -TERM "$p" 2>/dev/null; done
  for i in $(seq 1 20); do [[ -z "$(profile_pids)" ]] && return; sleep 0.25; done
  for p in $(profile_pids); do kill -KILL "$p" 2>/dev/null; done
}
pages() { curl -s -m 1 "http://127.0.0.1:$DEVPORT/json/list" | grep -c '"type": *"page"'; }

# Log every start (not the app's once-a-second --pages checks): ~/Library/Logs/SPE-Dashboard.log
LOG="$HOME/Library/Logs/SPE-Dashboard.log"
if [[ "$1" != "--pages" ]]; then
  {
    echo "$(date '+%Y-%m-%d %H:%M:%S')  SPE-Dashboard.command ${*:-(no args)}"
    [[ "$1" == "--watch" ]] && echo "    app pid $2: $(ps -o command= -p "$2" 2>/dev/null)  (its parent: $(ps -o command= -p "$(ps -o ppid= -p "$2" 2>/dev/null | tr -d ' ')" 2>/dev/null))"
  } >> "$LOG" 2>/dev/null
fi

case "$1" in
  --close) close_chrome; exit 0 ;;
  --pages) pages; exit 0 ;;
esac

PC="$(scutil --get LocalHostName 2>/dev/null || hostname -s)"
PC="$(printf '%s' "$PC" | tr -c 'A-Za-z0-9._-' '-' | cut -c1-40)"
[[ -n "$PC" ]] || PC="MAC"

SAVED="$(curl -sf -m 2 "$URL/api/window/$PC")"
# Pattern kept in a variable: macOS's Bash 3.2 treats an escaped ; inside [[ =~ ]] differently.
RE='^([0-9]+,[0-9]+);(-?[0-9]+,-?[0-9]+)$'
if [[ "$SAVED" =~ $RE ]]; then
  SIZE="${BASH_REMATCH[1]}"; POS="${BASH_REMATCH[2]}"
fi

ARGS=(--user-data-dir="$PROFILE" --autoplay-policy=no-user-gesture-required --no-proxy-server
      --no-first-run --no-default-browser-check --remote-debugging-port=$DEVPORT
      --window-size="$SIZE")
[[ -n "$POS" ]] && ARGS+=(--window-position="$POS")
ARGS+=(--app="$URL/?win=$PC")

# A dashboard Chrome still running from before would take over this launch and ignore the
# window size (Chrome reads it only at start-up), so quit it first.
if [[ -n "$(profile_pids)" ]]; then
  echo "Quitting the dashboard's Chrome that is still running..."
  close_chrome
fi

echo "Opening $URL/?win=$PC  size $SIZE  position ${POS:-auto}"
# -n: start a separate Chrome process for this profile, even if your normal Chrome is open.
open -na "Google Chrome" --args "${ARGS[@]}"

if [[ "$1" == "--watch" && "$2" =~ ^[0-9]+$ ]]; then
  # Watcher: when process $2 (the app) ends, however it ends, close the dashboard.
  nohup /bin/bash -c "while kill -0 $2 2>/dev/null; do sleep 1; done; /bin/bash '$0' --close" >/dev/null 2>&1 &
fi

if [[ "$1" == "--session" ]]; then
  ME=$$; LAUNCHER=$PPID
  say() { echo "$(date '+%Y-%m-%d %H:%M:%S')  session: $*" >> "$LOG" 2>/dev/null; }
  say "started by pid $LAUNCHER: $(ps -o command= -p "$LAUNCHER" 2>/dev/null)"
  # Watcher: if this script is killed outright (no chance to clean up), close the dashboard.
  nohup /bin/bash -c "while kill -0 $ME 2>/dev/null; do sleep 1; done; /bin/bash '$0' --close" >/dev/null 2>&1 &
  trap 'say "stopped by the launcher: closing the dashboard"; close_chrome; exit 0' TERM INT HUP
  seen=0; start=$(date +%s)
  while :; do
    sleep 1 & wait $!        # (wait lets a stop signal through at once)
    if ! kill -0 "$LAUNCHER" 2>/dev/null; then say "launcher exited: closing the dashboard"; close_chrome; exit 0; fi
    n=$(pages)
    if [[ "$n" -gt 0 ]]; then
      [[ $seen == 1 ]] || say "dashboard open"; seen=1
    elif [[ $seen == 1 || $(( $(date +%s) - start )) -gt 30 ]]; then
      say "dashboard closed"; close_chrome; exit 0
    fi
  done
fi