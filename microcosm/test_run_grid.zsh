#!/bin/zsh
# Tests run_grid.sh's start loop with stubs: a copy of the runner and its gate in a temp
# folder, run with an empty environment (HOME is the temp folder) plus pinned gate inputs,
# and stub heavy_run.sh, interpreter, sleep, date and rm. Never touches the real cache, out
# folder, heavy lock or fleet-ops files. Each case runs in its own process group under a
# 60-second limit that kills the whole group, and writes its output to a file, so a runner
# that hangs, or leaves a child behind, can't hang the test.
# usage: zsh microcosm/test_run_grid.zsh (with the grid test packages on Python's path)
src="${0:A:h}"
fail=0
# Import the producer once for all fixtures. No model or dataset is run.
producer=$(python -I - "$src" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import grid

configs = ["actual-2026-core", "actual-2026-decomp", "actual-2025"]
configs.extend(f"state-{state}" for state in grid.STATE_FIPS)
for config in configs:
    print(config, *(row[0] for row in grid.scenarios(config)))
PY
) || exit 2
source "$src/scenarios.zsh" || exit 2
typeset -A scenarios
while read -r config names; do
  scenarios[$config]=$names
  set_expected_scenarios "$config"
  if [[ "${(j: :)expected}" != "$names" ]]; then
    print -r -- "FAIL $config: grid.scenarios gives '$names', runner expects '$expected'"
    fail=1
  fi
done <<< "$producer"
(( fail )) || print -r -- "ok   runner matches grid.scenarios for all ${#scenarios} configurations"
setup() {  # a fresh copy of the runner in $T; stops the whole test if any setup step fails
  T=$(mktemp -d "${TMPDIR:-/tmp}/run-grid-test.XXXXXX") && [ -d "$T" ] && [[ $T == */run-grid-test.* ]] || { print -r -- "setup failed: no temp folder"; exit 2; }
  mkdir -p $T/microcosm/out $T/bin && : > $T/events || exit 2
  cp $src/run_grid.sh $src/scenarios.zsh $src/gate.zsh $src/gate_then.zsh $src/cutoff.zsh $T/microcosm/ || exit 2
  # The synthetic cfg, cfg2 and actual-x use the core scenarios.
  local config
  for config in $cfgs; do
    print -r -- "${scenarios[$config]:-$scenarios[actual-2026-core]}" > $T/$config.names || exit 2
  done
  cat > $T/py <<'EOF' || exit 2
#!/bin/zsh -f
# Stub interpreter: "-I -c ..." prints a version; "-I microcosm/grid.py <config>" ($3) acts per
# GRID_MODE. LATE_AFTER_RUN=1 moves the stub clock past any deadline once a configuration finishes;
# STOP_DURING_RUN=1 touches STOP while a configuration runs.
[[ $2 == -c ]] && { print 9.9.test; exit 0; }
d=microcosm/cache/9.9.test/$3
names=( $(<$STUB_DIR/$3.names) )
case ${GRID_MODE:-ok} in
  ok) mkdir -p $d || exit 1
      for name in $names; do print x > $d/$name.pkl.gz || exit 1; done
      print "{}" > $d/meta.json || exit 1
      [[ ${LATE_AFTER_RUN:-0} = 1 ]] && touch $STUB_DIR/late
      [[ ${STOP_DURING_RUN:-0} = 1 ]] && touch microcosm/out/STOP ;;
  exit2) exit 2 ;;
  disk_refusal) : > "$GATE_REFUSED_FILE"; exit 2 ;;
  exit79) exit 79 ;;
  steps) # One scenario per call, leaving any stale marker in place until the last.
      [[ $4 == --next ]] || exit 5
      mkdir -p $d
      for name in $names; do
        [[ -e $d/$name.pkl.gz ]] && continue
        print x > $d/$name.pkl.gz
        break
      done
      for name in $names; do [[ -s $d/$name.pkl.gz ]] || exit 0; done
      print "{}" > $d/meta.json ;;
  partial) mkdir -p $d; print x > $d/zero.pkl.gz; print "{}" > $d/meta.json ;;
  idle) ;;  # exits 0 and writes nothing
esac
exit 0
EOF
  cat > $T/heavy_run <<'EOF' || exit 2
#!/bin/zsh -f
# Stub heavy_run.sh: logs "slot", drops the label and runs the command, passing its exit status
# through. On the first call only: REFUSE_FIRST=1 shows the gate a load of 200 (STOP_AT_SLOT=1
# also touches STOP); STOP_CLEAR_GATE=1 touches STOP with the gate clear; SLOT_MAKES_LATE=1 moves
# the stub clock past any deadline, as if the slot took that long; HANG_AT_SLOT=1 hangs, leaving
# a background child; EXIT69_FIRST=1 exits 69 and runs nothing, as when the fleet's disk lines
# refuse. Past 6 calls it fails, so a retry loop ends the test instead of hanging it.
print slot >> $STUB_DIR/events
print "cap $HEAVY_CAP_MB disk $HEAVY_DISK_GB" >> $STUB_DIR/declared
n=$(grep -c slot $STUB_DIR/events)
(( n > 6 )) && { print -r -- "stub heavy_run: over 6 calls" >&2; exit 1; }
shift
if [[ $n = 1 ]]; then
  if [[ -n ${WRAPPER_EXIT:-} ]]; then
    d=microcosm/cache/9.9.test/cfg
    mkdir -p $d; : > $d/meta.json
    if [[ -n ${COMPLETE_AT_STOP:-} ]]; then "$@" || exit 1; fi
    exit $WRAPPER_EXIT
  fi
  [[ ${HANG_AT_SLOT:-0} = 1 ]] && { /bin/sleep 300 & print $! > $STUB_DIR/child.pid; /bin/sleep 300; }
  [[ ${EXIT69_FIRST:-0} = 1 ]] && exit 69
  [[ ${DISK_REFUSAL_FIRST:-0} = 1 ]] && export GRID_MODE=disk_refusal
  [[ ${STOP_CLEAR_GATE:-0} = 1 ]] && touch microcosm/out/STOP
  [[ ${SLOT_MAKES_LATE:-0} = 1 ]] && touch $STUB_DIR/late
  if [[ ${REFUSE_FIRST:-0} = 1 ]]; then
    [[ ${STOP_AT_SLOT:-0} = 1 ]] && touch microcosm/out/STOP
    LOAD1_OVERRIDE=200 "$@"; exit
  fi
fi
"$@"
EOF
  cat > $T/bin/sleep <<'EOF' || exit 2
#!/bin/zsh -f
# Stub sleep: logs "sleep" and returns at once. SLEEP_TOUCHES_STOP=1 touches STOP,
# SLEEP_MAKES_LATE=1 moves the stub clock past any deadline, SLEEP_CLEARS_HOLD=1 removes
# the hold file, SLEEP_FAILS=1 exits 1. Past 10 sleeps it first touches STOP, so a gate
# stuck closed, or a loop that ignores a failed sleep, ends the test.
print sleep >> $STUB_DIR/events
print -r -- "$@" >> $STUB_DIR/sleeps
(( $(grep -c sleep $STUB_DIR/events) > 10 )) && touch microcosm/out/STOP
[[ ${SLEEP_FAILS:-0} = 1 ]] && exit 1
[[ ${SLEEP_TOUCHES_STOP:-0} = 1 ]] && touch microcosm/out/STOP
[[ ${SLEEP_MAKES_LATE:-0} = 1 ]] && touch $STUB_DIR/late
[[ ${SLEEP_BREAKS_CLOCK:-0} = 1 ]] && touch $STUB_DIR/bad-clock
[[ ${SLEEP_CLEARS_HOLD:-0} = 1 ]] && /bin/rm -f $STUB_DIR/HOLD
exit 0
EOF
  cat > $T/bin/date <<'EOF' || exit 2
#!/bin/zsh -f
# Pin the epoch outside the no-start windows unless a stub has moved the clock.
if [[ "$*" == "+%s" ]]; then
  [[ -e $STUB_DIR/bad-clock || ${BAD_CLOCK:-} == empty ]] && exit 1
  [[ ${BAD_CLOCK:-} == plausible ]] && { print 100; exit 1; }
  [[ -e $STUB_DIR/late ]] && { print 99999999999; exit 0; }
  print "$STUB_EPOCH"
  exit 0
fi
exec /bin/date "$@"
EOF
  cat > $T/bin/rm <<'EOF' || exit 2
#!/bin/zsh -f
# Stub rm: on the runner's first removal of its refusal marker (the cleanup just before its
# first slot request), RM_TOUCHES_STOP=1 touches STOP and RM_MAKES_LATE=1 moves the stub
# clock past any deadline. Then it removes as asked.
if [[ "$*" == *gate-refused* && ! -e $STUB_DIR/rm-seen ]]; then
  : > $STUB_DIR/rm-seen
  [[ ${RM_TOUCHES_STOP:-0} = 1 ]] && touch microcosm/out/STOP
  [[ ${RM_MAKES_LATE:-0} = 1 ]] && touch $STUB_DIR/late
fi
exec /bin/rm "$@"
EOF
  chmod +x $T/py $T/heavy_run $T/bin/sleep $T/bin/date $T/bin/rm || { print -r -- "setup failed: stubs"; exit 2; }
}
cfgs=(cfg)
epoch=1797400800  # 2026-12-16 06:00 UTC
limit=60
run() {  # run <env assignments...>: runs the copy on $cfgs; sets out, rc, ev and secs
  local t0=$SECONDS
  env -i HOME=$T TMPDIR=${TMPDIR:-/tmp} PATH=$T/bin:/usr/bin:/bin:/usr/sbin:/sbin STUB_DIR=$T \
      HEAVY_RUN=$T/heavy_run PY=$T/py GRID_SLEEP_S=300 WS=$T/WRITE_STOP FREE_GB_OVERRIDE=80 \
      START_AT_GB=64.5 STUB_EPOCH=$epoch NOW_HM=0600 LOAD1_OVERRIDE=10.00 LOAD_MAX=110 MEM_FREE_PCT_OVERRIDE=80 MEM_AVAIL_GIB_OVERRIDE=80 "$@" \
      /usr/bin/perl -e 'my $t = shift; setpgrp(0, 0); my $p = fork; defined $p or die "fork: $!\n";
        if (!$p) { exec @ARGV or die "exec: $!\n" }
        $SIG{ALRM} = sub { print STDERR "test timeout: killed the runner group after ${t}s\n"; kill "-KILL", $$ };
        alarm $t; waitpid($p, 0); exit($? & 127 ? 128 + ($? & 127) : $? >> 8)' \
      $limit /bin/zsh -f $T/microcosm/run_grid.sh $cfgs > $T/run.out 2>&1
  rc=$?; secs=$(( SECONDS - t0 ))
  out=$(<$T/run.out)
  ev=$(tr '\n' ' ' < $T/events 2>/dev/null | sed 's/ $//')
}
expect() {  # expect <name> <condition status> : prints ok or FAIL with what happened
  if [ "$2" = 0 ]; then print -r -- "ok   $1"; else print -r -- "FAIL $1: rc $rc, events '$ev', out: $out"; fail=1; fi
  [[ $T == */run-grid-test.* ]] && /bin/rm -rf -- "$T"
}
meta() { [ -e $T/microcosm/cache/9.9.test/cfg/meta.json ]; }
soon() { echo $(( epoch + 3600 )); }
setup; run
[[ $rc = 0 && $ev == "slot" && $out == *"end cfg"* ]] && meta; expect "a clear gate runs the configuration once" $?
setup; run REFUSE_FIRST=1
[[ $rc = 0 && $ev == "slot sleep slot" && $out == *"waits again"* ]] && meta; expect "a gate closed at the slot sleeps, then retries" $?
setup; run GRID_MODE=exit79
[[ $rc = 1 && $ev == "slot" && $out == *"FAILED"* && $out != *"waits again"* ]]; expect "a configuration that exits 79 itself fails the batch, no retry" $?
setup; run REFUSE_FIRST=1 STOP_AT_SLOT=1
[[ $rc = 0 && $ev == "slot" && $out == *"STOP file present"* ]]; expect "STOP at the refused slot ends the batch before sleeping" $?
setup; run STOP_CLEAR_GATE=1
[[ $rc = 0 && $ev == "slot" && $out == *"STOP file present"* ]] && ! meta; expect "STOP touched while queued for the slot runs nothing" $?
setup; run RM_TOUCHES_STOP=1
[[ $rc = 0 && $ev == "" && $out == *"STOP file present"* ]]; expect "STOP touched during the pre-slot cleanup asks for no slot" $?
setup; run REFUSE_FIRST=1 SLEEP_TOUCHES_STOP=1
[[ $rc = 0 && $ev == "slot sleep" && $out == *"STOP file present"* ]]; expect "STOP during the retry sleep ends the batch, no second slot" $?
setup; run REFUSE_FIRST=1 SLEEP_MAKES_LATE=1 WAIT_UNTIL=$(soon)
[[ $rc = 1 && $ev == "slot sleep" && $out == *"gave up waiting"* ]]; expect "a deadline passed during the retry sleep gives up, no second slot" $?
setup; run REFUSE_FIRST=1 WAIT_UNTIL=1
[[ $rc = 1 && $ev == "slot" && $out == *"gave up waiting"* ]]; expect "a refusal past WAIT_UNTIL gives up before sleeping" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLEEP_TOUCHES_STOP=1
[[ $rc = 0 && $ev == "sleep" && $out == *"STOP file present"* ]]; expect "STOP during a gate wait that ends clear stops before the slot" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1
[[ $rc = 0 && $ev == "sleep slot" ]] && meta; expect "a gate wait that ends clear starts the configuration" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLEEP_MAKES_LATE=1 WAIT_UNTIL=$(soon)
[[ $rc = 1 && $ev == "sleep" && $out == *"gave up waiting"* ]]; expect "a gate wait that clears past the deadline gives up, no slot" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 RM_MAKES_LATE=1 WAIT_UNTIL=$(soon)
[[ $rc = 1 && $ev == "sleep" && $out == *"gave up waiting"* ]]; expect "a deadline passed during the pre-slot cleanup after a wait asks for no slot" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLOT_MAKES_LATE=1 WAIT_UNTIL=$(soon)
[[ $rc = 1 && $ev == "sleep slot" && $out == *"gave up waiting"* ]] && ! meta; expect "a deadline passed while queued after a wait runs nothing" $?
setup; run SLOT_MAKES_LATE=1 WAIT_UNTIL=$(soon)
[[ $rc = 0 && $ev == "slot" ]] && meta; expect "a start that never waited ignores a deadline passed while queued" $?
setup; run WAIT_UNTIL=1
[[ $rc = 0 && $ev == "slot" ]] && meta; expect "a clear gate past WAIT_UNTIL with no wait still starts" $?
setup; run MEM_FREE_PCT_MIN=none MEM_AVAIL_GIB_OVERRIDE=30
[[ $rc = 0 && $ev == "slot" ]] && meta; expect "a state placement starts on the percent-free line alone" $?
# The batch cutoff, end to end. 99999999999 is the stub clock's reading once it is "late".
cut() { print $1 > $T/microcosm/out/NO_START_AFTER; }
setup; cut 2026-01-01T00:00:00Z; run
[[ $rc = 0 && $ev == "" && $out == *"STOP file present"*"no configuration starts from 2026-01-01T00:00:00Z"* && -e $T/microcosm/out/STOP ]] && ! meta; expect "a passed cutoff ends the batch before any slot or sleep" $?
setup; cut 2099-01-01T00:00:00Z; run
[[ $rc = 0 && $ev == "slot" && ! -e $T/microcosm/out/STOP ]] && meta; expect "a cutoff to come lets the configuration run" $?
setup; cut 2099-01-01T00:00:00Z; run SLOT_MAKES_LATE=1
[[ $rc = 0 && $ev == "slot" && $out == *"STOP file present"* ]] && ! meta; expect "a cutoff that passes while queued runs nothing, with one slot and no sleep" $?
setup; cut 2099-01-01T00:00:00Z; run MEM_FREE_PCT_OVERRIDE=49 MEM_AVAIL_GIB_OVERRIDE=30 SLEEP_MAKES_LATE=1
[[ $rc = 0 && $ev == "sleep" && $out == *"no configuration starts from"* ]] && ! meta; expect "a cutoff that passes during a memory wait ends the batch, no slot" $?
setup; cut 2026-02-30T00:00:00Z; run
[[ $rc = 0 && $ev == sleep* && $ev != *slot* && $out == *"waiting before cfg: NO_START_AFTER '2026-02-30T00:00:00Z' unreadable"* ]]; expect "an impossible cutoff date waits and starts nothing" $?
setup; run EXIT69_FIRST=1
[[ $rc = 0 && $ev == "slot sleep slot" && $out == *"waits again"* ]] && meta; expect "heavy_run refusing for disk (exit 69) sleeps, then retries" $?
setup; /bin/rm $T/microcosm/cutoff.zsh; run
[[ $rc != 0 && $ev == "" ]]; expect "a missing cutoff.zsh ends the batch before any slot" $?
setup; print -r -- 'ask() { return 1; }' >> $T/microcosm/cutoff.zsh; run LOAD1_OVERRIDE=200
[[ $rc = 1 && -z $ev && $out == *"ask failed"* ]]; expect "ask failing before a slot stops the batch at high load" $?
setup; cut 2026-01-01T00:00:00Z; print -r -- 'ask() { return 1; }' >> $T/microcosm/cutoff.zsh; run
[[ $rc = 1 && -z $ev && $out == *"ask failed"* ]]; expect "ask failing after cutoff requests no slot" $?
setup; print -r -- 'ask() { [[ $1 != config_block_reason ]]; }' >> $T/microcosm/cutoff.zsh; run
[[ $rc = 1 && -z $ev && $out == *"ask failed"* ]]; expect "failure of just the configuration query stops the batch" $?
setup; run BAD_CLOCK=empty WAIT_UNTIL=1 MEM_FREE_PCT_OVERRIDE=49 MEM_AVAIL_GIB_OVERRIDE=30
[[ $rc = 1 && -z $ev && $out == *"cannot enforce WAIT_UNTIL"* ]]; expect "an unreadable epoch during a memory hold stops before sleeping" $?
setup; run BAD_CLOCK=plausible
[[ $rc = 1 && -z $ev && $out == *"cannot enforce WAIT_UNTIL"* ]]; expect "failed date cannot set the default deadline" $?
setup; run BAD_CLOCK=plausible WAIT_UNTIL=500 REFUSE_FIRST=1
[[ $rc = 1 && $ev == slot && $out == *"cannot enforce WAIT_UNTIL"* ]]; expect "a failed date at a refused slot prevents retry" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLEEP_BREAKS_CLOCK=1 WAIT_UNTIL=$(soon)
[[ $rc = 1 && $ev == sleep && $out == *"cannot enforce WAIT_UNTIL"* ]]; expect "a broken epoch after waiting prevents a slot request" $?
setup; run WAIT_UNTIL=bad
[[ $rc != 0 && -z $ev && $out == *"WAIT_UNTIL"* ]]; expect "a malformed deadline is refused" $?
cfgs=(actual-x)
setup; run MEM_AVAIL_GIB_OVERRIDE=30
[[ $rc = 0 && $ev == sleep* && $ev != *slot* && $out == *"under 40 GiB"* ]]; expect "a national configuration waits on 80% free but 30 GiB available" $?
setup; run MEM_AVAIL_GIB_OVERRIDE=40
[[ $rc = 0 && $ev == "slot" ]] && [ -e $T/microcosm/cache/9.9.test/actual-x/meta.json ]; expect "a national configuration starts at 40 GiB available" $?
setup; run GRID_MODE=steps
[[ $rc = 0 && $ev == "slot slot slot slot slot" && $out == *"4 scenarios done; asking for the next slot"*"end actual-x"* && $(sort -u $T/declared) == "cap 24576 disk 0.01" ]]; expect "a national configuration takes one slot per scenario" $?
setup; run GRID_MODE=steps REFUSE_FIRST=1
[[ $rc = 0 && $ev == "slot sleep slot slot slot slot slot" ]]; expect "and waits again when one slot is refused" $?
setup; run GRID_MODE=idle
[[ $rc = 1 && $ev == "slot" && $out == *"FAILED"* ]]; expect "a national run that writes no scenario fails, with no retry" $?
setup; run MEM_AVAIL_GIB_OVERRIDE=30 STATE_MEM_AVAIL_GIB_MIN=28
[[ $ev == sleep* && $ev != *slot* ]]; expect "the state placements' memory line doesn't loosen a national one" $?
cfgs=(actual-2026-core)
names=( ${=scenarios[$cfgs[1]]} )
setup; d=$T/microcosm/cache/9.9.test/$cfgs[1]; mkdir -p $d; print "{}" > $d/meta.json
for name in $names[1,3] unrelated extra; do print x > $d/$name.pkl.gz; done
run GRID_MODE=steps
[[ $rc = 0 && $ev == "slot slot" && -s $d/$names[4].pkl.gz && -s $d/$names[5].pkl.gz ]]; expect "a stale marker with two missing scenarios needs two slots even with extra files" $?
cfgs=(actual-2026-decomp)
names=( ${=scenarios[$cfgs[1]]} )
setup; d=$T/microcosm/cache/9.9.test/$cfgs[1]; mkdir -p $d; print "{}" > $d/meta.json
for name in $names; do print x > $d/$name.pkl.gz; done
run GRID_MODE=idle
[[ $rc = 0 && -z $ev && $out == *"already done"* ]]; expect "all twenty decomposition files and a marker skip the slot" $?
setup; d=$T/microcosm/cache/9.9.test/$cfgs[1]; mkdir -p $d
for name in $names[3,-1]; do print x > $d/$name.pkl.gz; done
run GRID_MODE=steps
[[ $rc = 0 && $ev == "slot slot" && $out == *"19 scenarios done"* ]]; expect "the first decomposition pair advances the count in both slots" $?
cfgs=(state-OR)
setup; run GRID_MODE=partial
[[ $rc = 1 && $ev == slot && $out == *"FAILED"* ]]; expect "a new marker with only one state scenario fails" $?
cfgs=(cfg)
setup; run MEM_FREE_PCT_OVERRIDE=42 MEM_AVAIL_GIB_OVERRIDE=20 STATE_MEM_FREE_PCT_MIN=40 STATE_CAP_MB=14336
[[ $rc = 0 && $ev == "slot" && $(<$T/declared) == "cap 14336 disk 0.01" ]] && meta; expect "a batch's own state memory line and cap reach the slot" $?
cfgs=(cfg cfg2)
for code in 73 137; do
  for complete in "" 1; do
    setup; run WRAPPER_EXIT=$code COMPLETE_AT_STOP=$complete
    [[ $rc = 1 && $ev == slot && $out == *"heavy_run exit $code"* && ! -e $T/microcosm/cache/9.9.test/cfg2 ]]
    expect "wrapper exit $code ends the batch with a ${complete:+complete }marker" $?
  done
done
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 LATE_AFTER_RUN=1 WAIT_UNTIL=$(soon)
[[ $rc = 0 && $ev == "sleep slot slot" && -e $T/microcosm/cache/9.9.test/cfg2/meta.json ]] && meta
expect "the wait flag resets per configuration: a clear second start past the deadline runs" $?
setup; run STOP_DURING_RUN=1
[[ $rc = 0 && $ev == "slot" && $out == *"end cfg"* && $out == *"STOP file present; ending before cfg2"* && ! -e $T/microcosm/cache/9.9.test/cfg2 ]] && meta
expect "STOP during a running configuration lets it finish and starts no other" $?
cfgs=(cfg)
setup; run GRID_SLEEP_S=0
[[ $rc = 2 && $ev == "" && $out == *"GRID_SLEEP_S must be"* ]]; expect "a zero wait between checks is refused before anything runs" $?
setup; run GRID_SLEEP_S=5m
[[ $rc = 2 && $ev == "" ]]; expect "a malformed wait between checks is refused" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_FAILS=1
[[ $rc = 1 && $ev == "sleep" && $out == *"sleep failed"* ]]; expect "a failed gate-wait sleep ends the batch, no slot" $?
setup; run REFUSE_FIRST=1 SLEEP_FAILS=1
[[ $rc = 1 && $ev == "slot sleep" && $out == *"sleep failed"* ]]; expect "a failed retry sleep ends the batch, no second slot" $?
limit=3
setup; run HANG_AT_SLOT=1
[[ $rc = 137 && $secs -lt 15 && $out == *"test timeout"* && -s $T/child.pid ]] && ! kill -0 $(<$T/child.pid) 2>/dev/null
expect "the time limit ends a hung runner and its background child" $?
limit=60
setup; touch $T/HOLD; run HOLD=$T/HOLD WAIT_UNTIL=$(( epoch + 1 )) SLEEP_MAKES_LATE=1
[[ $rc = 1 && $ev == sleep && $(<$T/sleeps) == 1 && $out == *"gave up waiting"* ]]
expect "an initial hold sleeps only the remaining second (slept $(<$T/sleeps))" $?
setup; run EXIT69_FIRST=1 WAIT_UNTIL=$(( epoch + 1 )) SLEEP_MAKES_LATE=1
[[ $rc = 1 && $ev == "slot sleep" && $(<$T/sleeps) == 1 && $out == *"gave up waiting"* ]]
expect "a refused slot sleeps only the remaining second (slept $(<$T/sleeps))" $?
setup; run DISK_REFUSAL_FIRST=1 WAIT_UNTIL=$(soon)
[[ $rc = 0 && $ev == "slot sleep slot" && $(<$T/sleeps) == 300 ]] && meta
expect "grid's pre-start disk refusal waits and retries" $?
setup; run DISK_REFUSAL_FIRST=1 WAIT_UNTIL=1
[[ $rc = 1 && $ev == slot && $out == *"gave up waiting"* ]] && ! meta
expect "grid's disk refusal past the deadline ends the batch" $?
setup; run GRID_MODE=exit2
[[ $rc = 1 && $ev == slot && $out == *"FAILED"* ]] && ! meta
expect "an unrelated exit 2 fails without retry" $?
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
