#!/bin/zsh -f
# usage: zsh -f microcosm/gate_then.zsh <command...>
# heavy_run.sh can queue for a slot for a long time and rechecks only disk and the
# fleet write-stop before it starts. run_grid.sh runs each configuration through this
# script, so the configuration gate (gate.zsh config_block_reason: hold file, no-start
# windows, free disk, load), the batch's STOP file and, for an attempt that waited, the
# batch's deadline are checked again once the slot is ours. If any of them says no, it
# exits 79 without running the command, heavy_run.sh gives the slot back,
# and run_grid.sh returns to waiting. heavy_run.sh never exits 79 itself (it uses 75
# for a niced start, 71 and 137), so run_grid.sh can't mistake its codes for this one.
here=${0:A:h}
# GATE_REFUSED_FILE (set by run_grid.sh) records the refusal apart from the exit status,
# so a command that happens to exit 79 doesn't read as a refusal.
refuse() {
  [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"
  print -r -- "$(date -u +%FT%TZ) gate closed when the heavy slot came free: $1" >&2
  exit 79
}
check_start() {
  local reason
  reason=$(ask "$@") || refuse "ask failed for $1"
  [ -z "$reason" ] || refuse "$reason"
}
# The cutoff comes first, so it ends the batch even when gate.zsh fails to load.
{ [ -r "$here/cutoff.zsh" ] && source "$here/cutoff.zsh" && (( ${+functions[ask]} )) } || refuse "cutoff.zsh did not load"
check_start cutoff_reason "$here/out"
{ [ -r "$here/gate.zsh" ] && source "$here/gate.zsh" } || refuse "gate.zsh did not load"
check_start config_block_reason
# The memory probes can span a scheduled limit change or the start of a closed window.
check_start load_block_reason
check_start window_block_reason
# GATE_DEADLINE (epoch seconds) is set by run_grid.sh only for an attempt that already
# waited, so a deadline that passed while that attempt queued for the slot refuses too.
if [ -n "${GATE_DEADLINE:-}" ]; then
  now=$(epoch_now) && [[ $now == <-> && $GATE_DEADLINE == <-> ]] || refuse "clock or deadline unreadable"
  (( now < GATE_DEADLINE )) || refuse "deadline passed while waiting"
fi
# The checks above take a moment, so the cutoff is read again last. Then STOP: one touched while
# heavy_run.sh queued also counts, since the configuration hasn't started.
check_start cutoff_reason "$here/out"
[ -e "$here/out/STOP" ] && refuse "STOP file present"
exec "$@"
