#!/bin/zsh
# Start grid configurations as a one-shot launchd job, so the run survives app
# restarts and idle pauses. The job boots itself out when the batch ends.
# usage: [PY=<python>] [<line>=<value>...] microcosm/launch_grid.sh <batch-name> <config>...
# Lines a batch can set, as Fleet ops grants them (their defaults are in run_grid.sh and gate.zsh):
#   START_AT_GB, STOP_BELOW_GB   free GB (1e9 bytes) to start a configuration and to keep it running
#   HQ_MIN_FREE_GB               heavy_run.sh's own whole-GB floor at the slot
#   LOAD_MAX                     the one-minute load a start must be under
#   LOAD_MAX_THEN, LOAD_MAX_FROM_S   the load line that replaces it, from that epoch second (set both or neither)
#   STATE_MEM_FREE_PCT_MIN, STATE_MEM_AVAIL_GIB_MIN, STATE_CAP_MB   the state placements' memory lines and cap
set -u
REPO="${0:A:h:h}"
: ${LOAD_MAX:=110} ${START_AT_GB:=64.5} ${STOP_BELOW_GB:=62.3}
lines=""
pass() {  # pass <pattern> <variable>...: checks each one that is set and adds it to the job's environment
  local want=$1 v; shift
  for v in "$@"; do
    (( ${(P)+v} )) || continue
    [[ ${(P)v} == ${~want} ]] || { print -r -- "$v can't be '${(P)v}'"; exit 2; }
    lines="$lines<key>$v</key><string>${(P)v}</string>"
  done
}
pass '<->(.<->|)' START_AT_GB STOP_BELOW_GB
pass '<1->' HQ_MIN_FREE_GB LOAD_MAX LOAD_MAX_FROM_S LOAD_MAX_THEN STATE_MEM_FREE_PCT_MIN STATE_MEM_AVAIL_GIB_MIN STATE_CAP_MB
(( STOP_BELOW_GB < START_AT_GB )) || { print -r -- "STOP_BELOW_GB must be under START_AT_GB"; exit 2; }
(( ${+LOAD_MAX_FROM_S} == ${+LOAD_MAX_THEN} )) || { print -r -- "set LOAD_MAX_FROM_S and LOAD_MAX_THEN together"; exit 2; }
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
<key>EnvironmentVariables</key><dict><key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string><key>HOME</key><string>$HOME</string><key>PY</key><string>${PY:-.venv/bin/python}</string>$lines</dict>
<key>StandardOutPath</key><string>$log</string>
<key>StandardErrorPath</key><string>$log</string>
</dict></plist>
PL
plutil -lint -s "$plist" && launchctl bootstrap "gui/$(id -u)" "$plist" && echo "started $label (log $log)"
