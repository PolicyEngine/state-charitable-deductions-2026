#!/bin/zsh
# Tests run_grid.sh's start loop with stubs: a copy of the runner and its gate in a temp
# folder, a stub heavy_run.sh and a stub interpreter. Never touches the real cache, out
# folder, heavy lock or fleet-ops files. usage: zsh microcosm/test_run_grid.zsh
src="${0:A:h}"
fail=0
setup() {  # a fresh copy of the runner in $T
  T=$(mktemp -d "${TMPDIR:-/tmp}/run-grid-test.XXXXXX")
  mkdir -p $T/microcosm/out
  cp $src/run_grid.sh $src/gate.zsh $src/gate_then.zsh $T/microcosm/
  cat > $T/py <<'EOF'
#!/bin/zsh -f
# Stub interpreter: "-I -c ..." prints a version; "-I microcosm/grid.py <config>" ($3) acts per GRID_MODE.
[[ $2 == -c ]] && { print 9.9.test; exit 0; }
case ${GRID_MODE:-ok} in
  ok) mkdir -p microcosm/cache/9.9.test/$3 && print "{}" > microcosm/cache/9.9.test/$3/meta.json ;;
  exit79) exit 79 ;;
esac
EOF
  cat > $T/heavy_run <<'EOF'
#!/bin/zsh -f
# Stub heavy_run.sh: counts calls; on the first call REFUSE_FIRST=1 shows the gate a load of
# 200 and STOP_FIRST=1 also touches the STOP file. Passes the command's exit status through.
# Past 5 calls it fails, so a retry loop ends the test instead of hanging it.
n=$(( $(cat $STUB_DIR/calls 2>/dev/null || print 0) + 1 )); print $n > $STUB_DIR/calls
(( n > 5 )) && { print -r -- "stub heavy_run: over 5 calls, stopping a retry loop" >&2; exit 1; }
shift
if [[ ${REFUSE_FIRST:-0} = 1 && $n = 1 ]]; then
  [[ ${STOP_FIRST:-0} = 1 ]] && touch microcosm/out/STOP
  LOAD1_OVERRIDE=200 "$@"
else "$@"; fi
EOF
  chmod +x $T/py $T/heavy_run
}
run() {  # run <env assignments...>: runs the copy, sets out, rc and calls
  out=$(env STUB_DIR=$T HEAVY_RUN=$T/heavy_run PY=$T/py GRID_SLEEP_S=0 WS=$T/WRITE_STOP \
        FREE_GB_OVERRIDE=80 NOW_HM=2200 LOAD1_OVERRIDE=10.00 "$@" zsh -f $T/microcosm/run_grid.sh cfg 2>&1); rc=$?
  calls=$(cat $T/calls 2>/dev/null || print 0)
}
expect() {  # expect <name> <condition result 0/1> <detail>
  if [ "$2" = 0 ]; then print -r -- "ok   $1"; else print -r -- "FAIL $1: $3"; fail=1; fi
}
setup; run
[[ $rc = 0 && $calls = 1 && -e $T/microcosm/cache/9.9.test/cfg/meta.json && $out == *"end cfg"* ]]
expect "a clear gate runs the configuration once" $? "rc $rc, calls $calls, out: $out"; rm -rf $T
setup; run REFUSE_FIRST=1
[[ $rc = 0 && $calls = 2 && -e $T/microcosm/cache/9.9.test/cfg/meta.json && $out == *"waits again"* ]]
expect "a gate closed at the slot waits and retries" $? "rc $rc, calls $calls, out: $out"; rm -rf $T
setup; run GRID_MODE=exit79
[[ $rc = 1 && $calls = 1 && $out == *"FAILED"* && $out != *"waits again"* ]]
expect "a configuration that exits 79 itself fails the batch, no retry" $? "rc $rc, calls $calls, out: $out"; rm -rf $T
setup; run REFUSE_FIRST=1 STOP_FIRST=1
[[ $rc = 0 && $calls = 1 && $out == *"STOP file present"* ]]
expect "STOP during a refusal ends the batch" $? "rc $rc, calls $calls, out: $out"; rm -rf $T
setup; run REFUSE_FIRST=1 WAIT_UNTIL=1
[[ $rc = 1 && $calls = 1 && $out == *"gave up waiting"* ]]
expect "a refusal past WAIT_UNTIL gives up" $? "rc $rc, calls $calls, out: $out"; rm -rf $T
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
