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
source "${0:A:h}/gate.zsh" || { print -r -- "$(date -u +%FT%TZ) gate.zsh did not load; refusing" >&2; [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"; exit 79; }
(( ${+functions[config_block_reason]} )) || { print -r -- "$(date -u +%FT%TZ) config_block_reason missing; refusing" >&2; [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"; exit 79; }
reason=""
# Batch cutoff (Fleet ops, 2026-12-15): out/NO_START_AFTER holds a UTC time written as
# YYYY-MM-DDTHH:MM:SSZ. From that time no configuration starts: this touches out/STOP, so
# run_grid.sh ends the batch rather than waiting, and a later launch resumes it once STOP and
# the cutoff are cleared. A cutoff that doesn't read as that form holds the start.
cut="${0:A:h}/out/NO_START_AFTER"
if [ -e "$cut" ]; then
  cut_t=$(head -1 "$cut" | tr -d '[:space:]')
  cut_s=""
  [[ $cut_t == [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z ]] && cut_s=$(date -j -u -f '%Y-%m-%dT%H:%M:%SZ' "$cut_t" +%s 2>/dev/null)
  if [[ $cut_s != <-> ]]; then reason="NO_START_AFTER '$cut_t' unreadable"
  elif (( ${NOW_S:-$(date +%s)} >= cut_s )); then : > "${0:A:h}/out/STOP"; reason="no configuration starts from $cut_t (touched STOP)"
  fi
fi
[ -z "$reason" ] && reason=$(config_block_reason)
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
