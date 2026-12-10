#!/bin/zsh
# Tests run_grid.sh's start loop with stubs: a copy of the runner and its gate in a temp
# folder, and stub heavy_run.sh, interpreter, sleep and date. Never touches the real cache,
# out folder, heavy lock or fleet-ops files. usage: zsh microcosm/test_run_grid.zsh
src="${0:A:h}"
fail=0
setup() {  # a fresh copy of the runner in $T; stops the whole test if the temp folder fails
  T=$(mktemp -d "${TMPDIR:-/tmp}/run-grid-test.XXXXXX") && [ -d "$T" ] && [ "$T" != / ] || { print -r -- "setup failed: no temp folder"; exit 2; }
  mkdir -p $T/microcosm/out $T/bin || exit 2
  cp $src/run_grid.sh $src/gate.zsh $src/gate_then.zsh $T/microcosm/ || exit 2
  cat > $T/py <<'EOF'
#!/bin/zsh -f
# Stub interpreter: "-I -c ..." prints a version; "-I microcosm/grid.py <config>" ($3) acts per
# GRID_MODE. LATE_AFTER_RUN=1 moves the stub clock past any deadline once a configuration finishes.
[[ $2 == -c ]] && { print 9.9.test; exit 0; }
case ${GRID_MODE:-ok} in
  ok) mkdir -p microcosm/cache/9.9.test/$3 && print "{}" > microcosm/cache/9.9.test/$3/meta.json
      [[ ${LATE_AFTER_RUN:-0} = 1 ]] && touch $STUB_DIR/late ;;
  exit79) exit 79 ;;
esac
EOF
  [ $? = 0 ] || exit 2
  cat > $T/heavy_run <<'EOF'
#!/bin/zsh -f
# Stub heavy_run.sh: logs "slot"; on the first call REFUSE_FIRST=1 shows the gate a load of
# 200 and STOP_AT_SLOT=1 touches STOP; STOP_CLEAR_GATE=1 touches STOP with the gate clear.
# Passes the command's exit status through. Past 5
# calls it fails, so a retry loop ends the test instead of hanging it.
print slot >> $STUB_DIR/events
n=$(grep -c slot $STUB_DIR/events)
(( n > 5 )) && { print -r -- "stub heavy_run: over 5 calls" >&2; exit 1; }
shift
[[ ${STOP_CLEAR_GATE:-0} = 1 && $n = 1 ]] && touch microcosm/out/STOP
if [[ ${REFUSE_FIRST:-0} = 1 && $n = 1 ]]; then
  [[ ${STOP_AT_SLOT:-0} = 1 ]] && touch microcosm/out/STOP
  LOAD1_OVERRIDE=200 "$@"
else "$@"; fi
EOF
  [ $? = 0 ] || exit 2
  cat > $T/bin/sleep <<'EOF'
#!/bin/zsh -f
# Stub sleep: logs "sleep" and returns at once. SLEEP_TOUCHES_STOP=1 touches STOP,
# SLEEP_MAKES_LATE=1 moves the stub clock past any deadline, SLEEP_CLEARS_HOLD=1 removes
# the hold file. Past 10 sleeps it touches STOP, so a gate stuck closed ends the test.
print sleep >> $STUB_DIR/events
[[ ${SLEEP_TOUCHES_STOP:-0} = 1 ]] && touch microcosm/out/STOP
[[ ${SLEEP_MAKES_LATE:-0} = 1 ]] && touch $STUB_DIR/late
[[ ${SLEEP_CLEARS_HOLD:-0} = 1 ]] && rm -f $STUB_DIR/HOLD
(( $(grep -c sleep $STUB_DIR/events) > 10 )) && touch microcosm/out/STOP
exit 0
EOF
  [ $? = 0 ] || exit 2
  cat > $T/bin/date <<'EOF'
#!/bin/zsh -f
# Stub date: "+%s" reads far in the future once SLEEP_MAKES_LATE has fired; otherwise the real date.
[[ "$*" == "+%s" && -e $STUB_DIR/late ]] && { print 99999999999; exit 0; }
exec /bin/date "$@"
EOF
  [ $? = 0 ] && chmod +x $T/py $T/heavy_run $T/bin/sleep $T/bin/date || { print -r -- "setup failed: stubs"; exit 2; }
}
cfgs=(cfg)
run() {  # run <env assignments...>: runs the copy on $cfgs with pinned gate inputs and stub
  # settings, under a 60-second alarm outside the runner; sets out, rc and ev
  out=$(env -u HOLD -u LOADAVG_RAW -u START_AT_GB -u LOAD_MAX -u WAIT_UNTIL -u GRID_MODE -u REFUSE_FIRST \
        -u STOP_AT_SLOT -u STOP_CLEAR_GATE -u SLEEP_TOUCHES_STOP -u SLEEP_MAKES_LATE -u SLEEP_CLEARS_HOLD -u LATE_AFTER_RUN \
        PATH=$T/bin:$PATH STUB_DIR=$T HEAVY_RUN=$T/heavy_run PY=$T/py GRID_SLEEP_S=300 WS=$T/WRITE_STOP \
        FREE_GB_OVERRIDE=80 NOW_HM=2200 LOAD1_OVERRIDE=10.00 "$@" \
        /usr/bin/perl -e 'alarm shift; exec @ARGV or die "exec: $!"' 60 zsh -f $T/microcosm/run_grid.sh $cfgs 2>&1); rc=$?
  ev=$(tr '\n' ' ' < $T/events 2>/dev/null | sed 's/ $//')
}
expect() {  # expect <name> <condition status> : prints ok or FAIL with what happened
  if [ "$2" = 0 ]; then print -r -- "ok   $1"; else print -r -- "FAIL $1: rc $rc, events '$ev', out: $out"; fail=1; fi
  rm -rf $T
}
meta() { [ -e $T/microcosm/cache/9.9.test/cfg/meta.json ]; }
setup; run
[[ $rc = 0 && $ev == "slot" && $out == *"end cfg"* ]] && meta; expect "a clear gate runs the configuration once" $?
setup; run REFUSE_FIRST=1
[[ $rc = 0 && $ev == "slot sleep slot" && $out == *"waits again"* ]] && meta; expect "a gate closed at the slot sleeps, then retries" $?
setup; run GRID_MODE=exit79
[[ $rc = 1 && $ev == "slot" && $out == *"FAILED"* && $out != *"waits again"* ]]; expect "a configuration that exits 79 itself fails the batch, no retry" $?
setup; run REFUSE_FIRST=1 STOP_AT_SLOT=1
[[ $rc = 0 && $ev == "slot" && $out == *"STOP file present"* ]]; expect "STOP at the refused slot ends the batch before sleeping" $?
setup; run STOP_CLEAR_GATE=1
[[ $rc = 0 && $ev == "slot" && $out == *"STOP file present"* && ! -e $T/microcosm/cache/9.9.test/cfg/meta.json ]]
expect "STOP touched while queued for the slot runs nothing" $?
setup; run REFUSE_FIRST=1 SLEEP_TOUCHES_STOP=1
[[ $rc = 0 && $ev == "slot sleep" && $out == *"STOP file present"* ]]; expect "STOP during the retry sleep ends the batch, no second slot" $?
setup; run REFUSE_FIRST=1 SLEEP_MAKES_LATE=1 WAIT_UNTIL=$(( $(/bin/date +%s) + 3600 ))
[[ $rc = 1 && $ev == "slot sleep" && $out == *"gave up waiting"* ]]; expect "a deadline passed during the retry sleep gives up, no second slot" $?
setup; run REFUSE_FIRST=1 WAIT_UNTIL=1
[[ $rc = 1 && $ev == "slot" && $out == *"gave up waiting"* ]]; expect "a refusal past WAIT_UNTIL gives up before sleeping" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLEEP_TOUCHES_STOP=1
[[ $rc = 0 && $ev == "sleep" && $out == *"STOP file present"* ]]; expect "STOP during a gate wait that ends clear stops before the slot" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1
[[ $rc = 0 && $ev == "sleep slot" ]] && meta; expect "a gate wait that ends clear starts the configuration" $?
setup; run WAIT_UNTIL=1
[[ $rc = 0 && $ev == "slot" ]] && meta; expect "a clear gate past WAIT_UNTIL with no wait still starts" $?
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 SLEEP_MAKES_LATE=1 WAIT_UNTIL=$(( $(/bin/date +%s) + 3600 ))
[[ $rc = 1 && $ev == "sleep" && $out == *"gave up waiting"* ]]; expect "a gate wait that clears past the deadline gives up, no slot" $?
cfgs=(cfg cfg2)
setup; touch $T/HOLD; run HOLD=$T/HOLD SLEEP_CLEARS_HOLD=1 LATE_AFTER_RUN=1 WAIT_UNTIL=$(( $(/bin/date +%s) + 3600 ))
[[ $rc = 0 && $ev == "sleep slot slot" && -e $T/microcosm/cache/9.9.test/cfg2/meta.json ]] && meta
expect "the wait flag resets per configuration: a clear second start past the deadline runs" $?
cfgs=(cfg)
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
