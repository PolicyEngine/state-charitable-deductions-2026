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
source "${0:A:h}/gate.zsh"
reason=$(config_block_reason)
# A STOP touched while heavy_run.sh queued also counts: the configuration hasn't started.
[ -z "$reason" ] && [ -e "${0:A:h}/out/STOP" ] && reason="STOP file present"
# GATE_DEADLINE (epoch seconds) is set by run_grid.sh only for an attempt that already
# waited, so a deadline that passed while that attempt queued for the slot refuses too.
[ -z "$reason" ] && [ -n "${GATE_DEADLINE:-}" ] && [ "$(date +%s)" -ge "$GATE_DEADLINE" ] && reason="deadline passed while waiting"
# GATE_REFUSED_FILE (set by run_grid.sh) records the refusal apart from the exit status,
# so a command that happens to exit 79 doesn't read as a refusal.
if [ -n "$reason" ]; then
  [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"
  print -r -- "$(date -u +%FT%TZ) gate closed when the heavy slot came free: $reason" >&2
  exit 79
fi
exec "$@"
