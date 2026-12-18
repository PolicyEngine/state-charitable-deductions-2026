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
# Probe resources and parse the cutoff before reading the clock once. Enforce the
# cutoff first, even if a probe failed, then apply the gate's time rules and deadline.
here=${0:A:h}
now=""
# GATE_REFUSED_FILE (set by run_grid.sh) records the refusal apart from the exit status,
# so a command that happens to exit 79 doesn't read as a refusal.
refuse() {
  [ -n "${GATE_REFUSED_FILE:-}" ] && : > "$GATE_REFUSED_FILE"
  print -r -- "${now:+epoch $now }gate closed when the heavy slot came free: $1" >&2
  exit 79
}
[ -r "$here/cutoff.zsh" ] && source "$here/cutoff.zsh" || refuse "cutoff.zsh did not load"

# ask runs its check in a subshell. An 'exit 0' there would look like an empty
# reason, so require the check to return and leave a completion line.
gate_rule() {
  (( ${+functions[$1]} )) || { print -r -- "$1 missing"; return 1; }
  "$@" || { print -r -- "$1 failed"; return 1; }
  print -r -- done
}
# Isolate both loads of gate.zsh. Only a completed phase prints 'ok' (with
# the sampled load for the probes), so even 'exit 0' during sourcing holds.
gate_phase() {
  [ -r "$here/gate.zsh" ] && source "$here/gate.zsh" >/dev/null || return 1
  (( ${+functions[ask]} )) || return 1
  local reason load
  if [[ $1 == probes ]]; then
    reason=$(ask gate_rule config_probe_reason) || reason="ask failed for config_probe_reason"
    load=$(load1) || reason="load unreadable"
  else
    reason=$(ask gate_rule load_block_reason "$2" "$3") || reason="ask failed for load_block_reason"
    if [[ $reason == done ]]; then
      reason=$(ask gate_rule window_block_reason "$2") || reason="ask failed for window_block_reason"
    fi
  fi
  if [[ $reason != done ]]; then print -r -- "${reason%$'\n'done}"; return 1; fi
  print -r -- "ok${load:+ $load}"
}
probes=$(gate_phase probes)
probe_rc=$?
read_cutoff "$here/out" || refuse "NO_START_AFTER '$cutoff_utc' unreadable"

# All time rules, including a queued attempt's deadline, share this one reading.
now=$(epoch_now) && [[ $now == <-> ]] || refuse "clock unreadable"
reason=$(cutoff_at "$here/out" "$now" "$cutoff_s" "$cutoff_utc") || refuse "cutoff check failed"
[[ -z $reason ]] || refuse "$reason"
(( probe_rc == 0 )) || refuse "${probes:-gate.zsh did not load}"
[[ $probes == 'ok '<->(.<->|) ]] || refuse "load unreadable or gate.zsh did not load"
result=$(gate_phase time "$now" "${probes#ok }") && [[ $result == ok ]] ||
  refuse "${result:-gate.zsh did not load}"
if [ -n "${GATE_DEADLINE:-}" ]; then
  [[ $GATE_DEADLINE == <-> ]] || refuse "deadline unreadable"
  (( now < GATE_DEADLINE )) || refuse "deadline passed while waiting"
fi
[ -e "$here/out/STOP" ] && refuse "STOP file present"
exec "$@"
