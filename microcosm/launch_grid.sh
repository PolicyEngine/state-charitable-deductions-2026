#!/bin/zsh
# Start grid configurations as a one-shot launchd job, so the run survives app
# restarts and idle pauses. The job boots itself out when the batch ends.
# usage: [PY=<python>] [LOAD_MAX=<load>] microcosm/launch_grid.sh <batch-name> <config>...
set -u
REPO="${0:A:h:h}"
[[ ${LOAD_MAX:=110} == <1-> ]] || { print -r -- "LOAD_MAX must be a positive whole number, not '$LOAD_MAX'"; exit 2; }
batch=$1; shift
label="com.maxghenis.giving-grid-$batch"
plist="$HOME/Library/LaunchAgents/$label.plist"
log="$REPO/microcosm/out/launchd-$batch.log"
args=""
for c in "$@"; do args="$args<string>$c</string>"; done
cat > "$plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array><string>/bin/zsh</string><string>$REPO/microcosm/grid_job.sh</string><string>$label</string>$args</array>
<key>RunAtLoad</key><true/>
<key>ProcessType</key><string>Interactive</string>
<key>EnvironmentVariables</key><dict><key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string><key>HOME</key><string>$HOME</string><key>PY</key><string>${PY:-.venv/bin/python}</string><key>LOAD_MAX</key><string>$LOAD_MAX</string></dict>
<key>StandardOutPath</key><string>$log</string>
<key>StandardErrorPath</key><string>$log</string>
</dict></plist>
PL
plutil -lint -s "$plist" && launchctl bootstrap "gui/$(id -u)" "$plist" && echo "started $label (log $log)"
