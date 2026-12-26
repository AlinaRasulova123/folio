#!/bin/bash
# Set up a nightly price refresh on macOS via launchd.
# Run once from the project root:   bash scripts/setup_nightly_refresh.sh
#
# It figures out the paths itself, writes a LaunchAgent, and loads it so the
# price store refreshes every morning automatically. Re-run it any time to
# change the time or reinstall.

set -e

# ---- when to run (local time). 06:00 captures the US market close that
#      happens ~04:00 Bangkok, so the morning data really is yesterday's close.
HOUR=6
MINUTE=0

# ---- resolve absolute paths (launchd needs absolute paths, no ~) ----
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LABEL="com.folio.pricerefresh"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

# prefer the project's venv python, fall back to system python3
if [ -x "$PROJECT_DIR/.venv/bin/python" ]; then
  PY="$PROJECT_DIR/.venv/bin/python"
else
  PY="$(command -v python3)"
fi

mkdir -p "$HOME/Library/LaunchAgents" "$PROJECT_DIR/logs"

cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>$PROJECT_DIR/scripts/refresh_prices.py</string>
  </array>
  <key>WorkingDirectory</key><string>$PROJECT_DIR</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key><integer>$HOUR</integer>
    <key>Minute</key><integer>$MINUTE</integer>
  </dict>
  <key>StandardOutPath</key><string>$PROJECT_DIR/logs/launchd.out.log</string>
  <key>StandardErrorPath</key><string>$PROJECT_DIR/logs/launchd.err.log</string>
</dict>
</plist>
PLISTEOF

# reload (unload first in case it already exists)
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"

printf '\nNightly refresh installed.\n'
printf '  Python : %s\n' "$PY"
printf '  Script : %s/scripts/refresh_prices.py\n' "$PROJECT_DIR"
printf '  Time   : %02d:%02d every day (local time)\n' "$HOUR" "$MINUTE"
printf '  Log    : %s/logs/price_refresh.log\n\n' "$PROJECT_DIR"
printf 'Test it now (runs the full refresh immediately):\n'
printf '  launchctl start %s\n\n' "$LABEL"
printf 'To stop the nightly job later:\n'
printf '  launchctl unload %s\n\n' "$PLIST"
