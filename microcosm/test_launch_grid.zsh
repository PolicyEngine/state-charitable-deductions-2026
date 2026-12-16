#!/bin/zsh
# Tests launch_grid.sh with a temp HOME and stub launchctl and plutil, so nothing is started:
# the lines a batch sets reach the job's environment, and malformed ones are refused.
# usage: zsh microcosm/test_launch_grid.zsh
src="${0:A:h}"; fail=0
T=$(mktemp -d "${TMPDIR:-/tmp}/launch-test.XXXXXX") && [[ $T == */launch-test.* ]] || { print "setup failed"; exit 2; }
mkdir -p $T/bin $T/Library/LaunchAgents $T/repo/microcosm && cp $src/launch_grid.sh $T/repo/microcosm/ || exit 2
for b in launchctl plutil; do print -r -- '#!/bin/zsh -f
exit 0' > $T/bin/$b && chmod +x $T/bin/$b || exit 2; done
P=$T/Library/LaunchAgents/com.maxghenis.giving-grid-t.plist
go() { /bin/rm -f $P; out=$(env -i HOME=$T PATH=$T/bin:/usr/bin:/bin "$@" /bin/zsh -f $T/repo/microcosm/launch_grid.sh t cfg 2>&1); rc=$?; }
val() { /usr/bin/plutil -extract EnvironmentVariables.$1 raw -o - $P 2>/dev/null || print unset; }
expect() { if [ "$2" = 0 ]; then print -r -- "ok   $1"; else print -r -- "FAIL $1: rc $rc, $out"; fail=1; fi; }
go; [[ $rc = 0 && $(val LOAD_MAX) == 110 && $(val START_AT_GB) == 64.5 && $(val STOP_BELOW_GB) == 62.3 && $(val HQ_MIN_FREE_GB) == unset ]]; expect "the defaults" $?
go LOAD_MAX=300 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=1797422400 START_AT_GB=58.55 STOP_BELOW_GB=57.0 HQ_MIN_FREE_GB=58 STATE_CAP_MB=14336 STATE_MEM_FREE_PCT_MIN=40 STATE_MEM_AVAIL_GIB_MIN=28
[[ $rc = 0 && "$(for v in LOAD_MAX LOAD_MAX_THEN LOAD_MAX_FROM_S START_AT_GB STOP_BELOW_GB HQ_MIN_FREE_GB STATE_CAP_MB STATE_MEM_FREE_PCT_MIN STATE_MEM_AVAIL_GIB_MIN; do val $v; done | tr '\n' ' ')" == "300 150 1797422400 58.55 57.0 58 14336 40 28 " ]]; expect "a batch's own lines reach the job" $?
for bad in LOAD_MAX=lots LOAD_MAX= START_AT_GB=low STOP_BELOW_GB=-1 HQ_MIN_FREE_GB=58.5 STATE_CAP_MB=0 "LOAD_MAX=1</string>" START_AT_GB=57 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=1; do
  go "$bad"
  if [[ $bad == LOAD_MAX= ]]; then [[ $rc = 0 && $(val LOAD_MAX) == 110 ]]; expect "an empty line takes the default" $?
  else [[ $rc = 2 && ! -e $P ]]; expect "refused: $bad" $?; fi
done
/bin/rm -rf -- "$T"
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
