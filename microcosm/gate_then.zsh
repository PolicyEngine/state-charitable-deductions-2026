#!/bin/zsh -f
# usage: zsh -f microcosm/gate_then.zsh <command...>
# heavy_run.sh can queue for a slot for a long time and rechecks only disk and the
# fleet write-stop before it starts. run_grid.sh runs each configuration through this
# script, so the configuration gate (gate.zsh: hold file, no-start
# windows, free disk, load), the batch's STOP file and, for an attempt that waited, the
# batch's deadline are checked again once the slot is ours. If any of them says no, it
# exits 79 without running the command, heavy_run.sh gives the slot back,
# and run_grid.sh returns to waiting. heavy_run.sh never exits 79 itself (it uses 75
# for a niced start, 71 and 137), so run_grid.sh can't mistake its codes for this one.
here=${0:A:h}
now=""
# GATE_REFUSED_FILE (set by run_grid.sh) records the refusal apart from the exit status,
# so a command that happens to exit 79 doesn't read as a refusal.
refuse() {
  [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"
  print -r -- "${now:+epoch $now }gate closed when the heavy slot came free: $1" >&2
  exit 79
}
check_start() {
  local reason
  reason=$(ask "$@") || refuse "ask failed for $1"
  [ -z "$reason" ] || refuse "$reason"
}
{ [ -r "$here/cutoff.zsh" ] && source "$here/cutoff.zsh" && (( ${+functions[ask]} )) } || refuse "cutoff.zsh did not load"
# Finish all probes first. Defer a refusal so a passed cutoff can still end the batch
# when memory is short or even when gate.zsh fails to load.
if [ -r "$here/gate.zsh" ] && source "$here/gate.zsh"; then
  blocked=$(ask config_probe_reason) || blocked="ask failed for config_probe_reason"
  load=$(load1) || blocked="load unreadable"
else
  blocked="gate.zsh did not load"
fi
read_cutoff "$here/out" || refuse "NO_START_AFTER '$cutoff_utc' unreadable"

# All time rules, including a queued attempt's deadline, share this one reading.
now=$(epoch_now) && [[ $now == <-> ]] || refuse "clock unreadable"
check_start cutoff_at "$here/out" "$now" "$cutoff_s" "$cutoff_utc"
[ -z "$blocked" ] || refuse "$blocked"
check_start load_block_reason "$now" "$load"
check_start window_block_reason "$now"
if [ -n "${GATE_DEADLINE:-}" ]; then
  [[ $GATE_DEADLINE == <-> ]] || refuse "deadline unreadable"
  (( now < GATE_DEADLINE )) || refuse "deadline passed while waiting"
fi
[ -e "$here/out/STOP" ] && refuse "STOP file present"
exec "$@"
