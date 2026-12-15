#!/bin/zsh
# Run grid configurations one at a time, each under the machine's heavy-run lock,
# so other sessions' heavy jobs can take the lock between configurations.
# usage: [PY=<python>] microcosm/run_grid.sh [--py=<python>] <config>...   (finished scenarios are skipped)
# PY picks the model: .venv/bin/python (policyengine-us 2.154.1, the default) or
# .venv-bundle/bin/python (the certified bundle, policyengine-us 2.2.2). Results
# go to microcosm/cache/<policyengine-us version>/<config>.
#
# Disk lines (Fleet ops, 2026-11-28): a configuration starts only with at least
# START_AT_GB free (1e9 bytes) and while ~/reviews/fleet-ops/WRITE_STOP is absent
# (only its existence is read; never touch that name); grid.py stops itself below
# 62.3 (Fleet ops lines from 22:35Z; 72/70.3 before 18:16Z, 66/64.3 to 22:35Z). Before each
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
# A configuration that ends without its meta.json failed: the batch stops there.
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
export START_AT_GB=${START_AT_GB:-64.5}
WAIT_UNTIL=${WAIT_UNTIL:-$(( $(date +%s) + 172800 ))}
HEAVY_RUN=${HEAVY_RUN:-$HOME/reviews/us-hub/scripts/heavy_run.sh}   # tests substitute a stub
GRID_SLEEP_S=${GRID_SLEEP_S:-300}
[[ $GRID_SLEEP_S == <1-> ]] || { print -r -- "GRID_SLEEP_S must be a positive whole number of seconds, not '$GRID_SLEEP_S'"; exit 2; }
export GATE_REFUSED_FILE=$PWD/microcosm/out/gate-refused.$$
source microcosm/gate.zsh
over=0
for c in "$@"; do
  case $c in --py=*) set_py "${c#--py=}"; print -r -- "$(date -u +%FT%TZ) now using $PY (policyengine-us $VER)"; continue ;; esac
  [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
  [ -e "$C/$c/meta.json" ] && { print -r -- "$(date -u +%FT%TZ) $c already done at $VER"; continue; }
  # The national configurations need the GiB line; see MEM_FREE_PCT_MIN in gate.zsh.
  case $c in actual-*) export MEM_FREE_PCT_MIN=none ;; *) unset MEM_FREE_PCT_MIN ;; esac
  waited=0
  while :; do
    while reason=$(config_block_reason); [ -n "$reason" ]; do
      if [ "$(date +%s)" -ge "$WAIT_UNTIL" ]; then print -r -- "$(date -u +%FT%TZ) gave up waiting before $c ($reason)"; exit 1; fi
      [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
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
    if [ $waited = 1 ] && [ "$(date +%s)" -ge "$WAIT_UNTIL" ]; then print -r -- "$(date -u +%FT%TZ) gave up waiting before $c (deadline passed while waiting)"; exit 1; fi
    [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
    HEAVY_CAP_MB=24576 "$HEAVY_RUN" "giving-$VER-$c" zsh -f microcosm/gate_then.zsh $PY -I microcosm/grid.py "$c" \
      2>>microcosm/out/grid.err
    rc=$?
    if [ -e "$GATE_REFUSED_FILE" ] && [ ! -e "$C/$c/meta.json" ]; then
      rm -f "$GATE_REFUSED_FILE"
      print -r -- "$(date -u +%FT%TZ) gate closed when the heavy slot came free; $c waits again"; waited=1
      [ -e microcosm/out/STOP ] && { print -r -- "$(date -u +%FT%TZ) STOP file present; ending before $c"; exit 0; }
      if [ "$(date +%s)" -ge "$WAIT_UNTIL" ]; then print -r -- "$(date -u +%FT%TZ) gave up waiting before $c (gate closed at the slot)"; exit 1; fi
      sleep $GRID_SLEEP_S || { print -r -- "$(date -u +%FT%TZ) sleep failed; ending before $c"; exit 1; }; continue
    fi
    break
  done
  if [ ! -e "$C/$c/meta.json" ]; then
    print -r -- "$(date -u +%FT%TZ) $c FAILED (heavy_run exit $rc; no meta.json); ending the batch"; exit 1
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
