#!/bin/zsh
# Run grid configurations one at a time, each under the machine's heavy-run lock,
# so other sessions' heavy jobs can take the lock between configurations.
# usage: [PY=<python>] microcosm/run_grid.sh [--py=<python>] <config>...   (finished scenarios are skipped)
# PY picks the model: .venv/bin/python (policyengine-us 2.154.1, the default) or
# .venv-bundle/bin/python (the certified bundle, policyengine-us 2.2.2). Results
# go to microcosm/cache/<policyengine-us version>/<config>.
#
# Disk lines (Fleet ops, 2026-11-28): a configuration starts only with at least
# START_AT_GB free (1e9 bytes; launch_grid.sh passes on a batch's own lines) and while ~/reviews/fleet-ops/WRITE_STOP is absent
# (only its existence is read; never touch that name); grid.py stops itself below
# STOP_BELOW_GB, 62.3 unless the batch sets it (Fleet ops lines from 22:35Z; 72/70.3 before 18:16Z, 66/64.3 to 22:35Z). Before each
# configuration this waits, checking every 5 minutes, until free disk reaches the
# line, and gives up at WAIT_UNTIL (epoch seconds; default 48 hours from start).
# From 2026-12-01 the checks live in microcosm/gate.zsh (config_block_reason): it also
# refuses a configuration start inside the 00:25-00:35, 04:25-04:35, 08:25-08:35 and
# 16:25-16:35Z no-start windows, while the file named by HOLD exists (if HOLD is set), and
# while the one-minute load average is LOAD_MAX (110) or more (or unreadable). heavy_run.sh can queue
# for a slot, so microcosm/gate_then.zsh checks the gate and STOP again once the slot is ours.
# WAIT_UNTIL bounds waiting: a configuration that waited at the gate, or was refused at its
# slot, gives up at the first check after it passes. The runner checks it after each wait (so
# at most GRID_SLEEP_S late), just before each slot request, and gate_then.zsh checks it once
# heavy_run.sh grants the slot. The runner can't see heavy_run.sh's own queue, so a ticket
# still queued at the deadline stays there until its slot comes; then it runs nothing and the
# batch ends. A configuration that found the gate clear starts however late it is.
# GRID_SLEEP_S (default 300) is the wait between checks, at least 1. Free disk can still fall
# between gate_then.zsh's check and grid.py's own: grid.py then exits before writing meta.json
# and the batch ends, as for any failed configuration.
# Each request declares HEAVY_DISK_GB=0.01, above the 1 to 8 MB a run writes, so
# heavy_run.sh also checks the fleet's current small-writer lines (disk_lines.py) before the
# ticket, at the slot and every 10 seconds while the configuration runs.
# A batch cutoff in microcosm/out/NO_START_AFTER (cutoff.zsh) is checked before every wait and slot.
# A configuration needs its meta.json and all named scenario files to be complete.
# Touch microcosm/out/STOP to end the batch before its next configuration. The runner checks
# STOP before each slot request and gate_then.zsh checks it once the slot is granted; a STOP
# touched after that lets the running configuration finish and ends the batch before the next.
# Fleet ops' size rule (2026-11-28): if two configurations in a row each leave more
# than 10 MB in the cache, the driver touches STOP itself and says so in its log.
cd "${0:A:h}/.."
# A --py=<python> argument switches the interpreter for the configurations after it.
set_py() {
  PY=$1
  VER=$($PY -I -c 'import importlib.metadata as m; print(m.version("policyengine-us"))') || { print -r -- "cannot read policyengine-us from $PY"; exit 1; }
  C=microcosm/cache/$VER
}
set_py ${PY:-.venv/bin/python}
export START_AT_GB=${START_AT_GB:-64.5} STOP_BELOW_GB=${STOP_BELOW_GB:-62.3}
HEAVY_RUN=${HEAVY_RUN:-$HOME/reviews/us-hub/scripts/heavy_run.sh}   # tests substitute a stub
GRID_SLEEP_S=${GRID_SLEEP_S:-300}
[[ $GRID_SLEEP_S == <1-> ]] || { print -r -- "GRID_SLEEP_S must be a positive whole number of seconds, not '$GRID_SLEEP_S'"; exit 2; }
export GATE_REFUSED_FILE=$PWD/microcosm/out/gate-refused.$$
source microcosm/gate.zsh && source microcosm/cutoff.zsh || { print -r -- "gate.zsh or cutoff.zsh did not load"; exit 1; }
clock_error() { print -r -- "clock unreadable; cannot enforce WAIT_UNTIL" >&2; exit 1; }
if [[ -z ${WAIT_UNTIL:-} ]]; then
  now=$(epoch_now) && [[ $now == <-> ]] || clock_error
  WAIT_UNTIL=$(( now + 172800 ))
fi
[[ $WAIT_UNTIL == <-> ]] || { print -r -- "WAIT_UNTIL must be an epoch in seconds" >&2; exit 2; }
check_deadline() {
  local now
  now=$(epoch_now) && [[ $now == <-> ]] || clock_error
  if (( now >= WAIT_UNTIL )); then
    print -r -- "$(date -u +%FT%TZ) gave up waiting before $c ($1)"
    exit 1
  fi
}
# Why the next configuration can't ask for a slot yet (empty when it can). The batch cutoff
# (out/NO_START_AFTER) comes first; past it, cutoff_reason touches STOP, which ends the batch.
why_wait() {
  local r
  r=$(ask cutoff_reason microcosm/out) || return 1
  if [[ -z $r ]]; then r=$(ask config_block_reason) || return 1; fi
  print -r -- "$r"
}
# Mirror grid.scenarios without loading the model in the waiting process. A stale marker
# can survive several --next calls, and unrelated pickles must not count as progress.
core=(observed observed_bump zero zero_bump zero_share)
decomp=()
for reform in no_170p no_floor no_68 no_all; do
  for scenario in $core; do decomp+=("${scenario}_$reform"); done
done
count_scenarios() {
  local scenario
  have=0
  for scenario in $expected; do
    [[ -f $C/$c/$scenario.pkl.gz && -s $C/$c/$scenario.pkl.gz ]] && (( ++have ))
  done
}
complete() { [[ -f $C/$c/meta.json && -s $C/$c/meta.json && $have == $#expected ]]; }
over=0
for c in "$@"; do
  case $c in --py=*) set_py "${c#--py=}"; print -r -- "$(date -u +%FT%TZ) now using $PY (policyengine-us $VER)"; continue ;; esac
  [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
  if [[ $c == actual-2026-decomp ]]; then expected=($decomp); else expected=($core); fi
  count_scenarios
  complete && { print -r -- "$(date -u +%FT%TZ) $c already done at $VER"; continue; }
  # The national configurations need the GiB line; see MEM_FREE_PCT_MIN in gate.zsh. They run one
  # scenario per heavy slot (--next), so other sessions' jobs can take the slot in between. A
  # batch can set the state placements' own memory lines and heavy_run.sh memory cap.
  case $c in
    actual-*) export MEM_FREE_PCT_MIN=none MEM_AVAIL_GIB_MIN=40; cap=24576; next=(--next) ;;
    *) export MEM_FREE_PCT_MIN=${STATE_MEM_FREE_PCT_MIN:-50} MEM_AVAIL_GIB_MIN=${STATE_MEM_AVAIL_GIB_MIN:-40}; cap=${STATE_CAP_MB:-24576}; next=() ;;
  esac
  waited=0
  while :; do
    while :; do
      reason=$(why_wait) || { print -r -- "gate ask failed before $c; ending the batch" >&2; exit 1; }
      [[ -n $reason ]] || break
      [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c ($reason)"; exit 0; }
      check_deadline "$reason"
      print -r -- "$(date -u +%FT%TZ) waiting before $c: $reason"
      sleep $GRID_SLEEP_S || { print -r -- "$(date -u +%FT%TZ) sleep failed; ending before $c"; exit 1; }; waited=1
    done
    print -r -- "$(date -u +%FT%TZ) $c ready at policyengine-us $VER (free $(free_gb) GB); asking for a heavy slot"
    # gate_then.zsh checks the gate again once heavy_run.sh hands over a slot; if it has
    # closed, it leaves GATE_REFUSED_FILE and runs nothing.
    rm -f "$GATE_REFUSED_FILE"
    # For an attempt that waited, gate_then.zsh also refuses if the deadline passes while it
    # queues for the slot. A start that never waited ignores the deadline throughout.
    if [ $waited = 1 ]; then export GATE_DEADLINE=$WAIT_UNTIL; else unset GATE_DEADLINE; fi
    # Last, just before asking for a slot: WAIT_UNTIL after any wait, then STOP, since either
    # can change during a sleep that ends with the gate clear.
    if [ $waited = 1 ]; then check_deadline "deadline passed while waiting"; fi
    [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
    had=$have
    HEAVY_CAP_MB=$cap HEAVY_DISK_GB=0.01 "$HEAVY_RUN" "giving-$VER-$c" zsh -f microcosm/gate_then.zsh $PY -I microcosm/grid.py "$c" $next \
      2>>microcosm/out/grid.err
    rc=$?
    if (( rc == 73 || rc == 137 )); then
      print -r -- "$(date -u +%FT%TZ) $c FAILED (heavy_run exit $rc); ending the batch"
      exit 1
    fi
    count_scenarios
    # heavy_run.sh exits 69, running nothing, when the fleet's disk lines or its write-stop refuse.
    if { [ -e "$GATE_REFUSED_FILE" ] || [ $rc = 69 ]; } && ! complete; then
      rm -f "$GATE_REFUSED_FILE"
      print -r -- "$(date -u +%FT%TZ) gate closed when the heavy slot came free; $c waits again"; waited=1
      [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
      check_deadline "gate closed at the slot"
      sleep $GRID_SLEEP_S || { print -r -- "$(date -u +%FT%TZ) sleep failed; ending before $c"; exit 1; }; continue
    fi
    # A national configuration with scenarios left asks for its next slot.
    if (( $#next && rc == 0 && have > had && have < $#expected )); then
      print -r -- "$(date -u +%FT%TZ) $c: $have scenarios done; asking for the next slot"
      [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending during $c (finished scenarios are kept)"; exit 0; }
      continue
    fi
    break
  done
  if ! complete; then
    print -r -- "$(date -u +%FT%TZ) $c FAILED (heavy_run exit $rc; missing metadata or scenarios); ending the batch"; exit 1
  fi
  mb=$(du -sk "$C/$c" | awk '{printf "%.1f", $1/1024}')
  print -r -- "$(date -u +%FT%TZ) end $c at $VER ($mb MB; free $(free_gb) GB)"
  [ -e microcosm/out/FIRST_SIZE ] || print -r -- "$VER/$c $mb MB $(date -u +%FT%TZ)" > microcosm/out/FIRST_SIZE
  if awk -v m="$mb" 'BEGIN{exit !(m>10)}'; then over=$((over + 1)); else over=0; fi
  if [ $over -ge 2 ]; then
    touch microcosm/out/STOP
    print -r -- "$(date -u +%FT%TZ) SIZE RULE: two configurations in a row over 10 MB; touched STOP, tell Fleet ops"; exit 0
  fi
done
