#!/bin/zsh
# Test only the plist writer with a temp HOME, so nothing is started:
# the lines a batch sets reach the job's environment, and malformed ones are refused.
# usage: zsh microcosm/test_launch_grid.zsh
src="${0:A:h}"; fail=0
T=$(mktemp -d "${TMPDIR:-/tmp}/launch-test.XXXXXX") && [[ $T == */launch-test.* ]] || { print "setup failed"; exit 2; }
mkdir -p $T/Library/LaunchAgents $T/repo/microcosm || exit 2
writer=$T/repo/microcosm/write_plist.zsh
sed '/^plutil -lint/,$d' "$src/launch_grid.sh" > "$writer" || exit 2
[[ $(tail -1 "$writer") == PL ]] && ! grep -q launchctl "$writer" || exit 2
P=$T/Library/LaunchAgents/com.maxghenis.giving-grid-t.plist
go() { /bin/rm -f $P; out=$(env -i HOME=$T PATH=/usr/bin:/bin "$@" /bin/zsh -f "$writer" t cfg 2>&1); rc=$?; }
# Some plutil releases print a missing key's error on stdout, so keep the output only on success.
val() { local v; v=$(/usr/bin/plutil -extract EnvironmentVariables.$1 raw -o - $P 2>/dev/null) && print -r -- "$v" || print unset; }
expect() { if [ "$2" = 0 ]; then print -r -- "ok   $1"; else print -r -- "FAIL $1: rc $rc, $out"; fail=1; fi; }
go; d="$(val LOAD_MAX) $(val START_AT_GB) $(val STOP_BELOW_GB) $(val HQ_MIN_FREE_GB)"
[[ $rc = 0 && $d == "110 64.5 62.3 unset" ]]; r=$?; out="$out (read $d)"; expect "the defaults" $r
go LOAD_MAX=300 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=1797422400 START_AT_GB=58.55 STOP_BELOW_GB=57.0 HQ_MIN_FREE_GB=58 STATE_CAP_MB=14336 STATE_MEM_FREE_PCT_MIN=40 STATE_MEM_AVAIL_GIB_MIN=28
[[ $rc = 0 && "$(for v in LOAD_MAX LOAD_MAX_THEN LOAD_MAX_FROM_S START_AT_GB STOP_BELOW_GB HQ_MIN_FREE_GB STATE_CAP_MB STATE_MEM_FREE_PCT_MIN STATE_MEM_AVAIL_GIB_MIN; do val $v; done | tr '\n' ' ')" == "300 150 1797422400 58.55 57.0 58 14336 40 28 " ]]; expect "a batch's own lines reach the job" $?
# Feed the scheduled lines from the plist into the gate without starting a job.
batch_load() {
  local WS=$T/WRITE_STOP MARGIN_FILE=$T/margin LOAD1_OVERRIDE=200 NOW_S=$1
  source "$src/gate.zsh" || exit 2
  LOAD_MAX=$(val LOAD_MAX) LOAD_MAX_FROM_S=$(val LOAD_MAX_FROM_S) LOAD_MAX_THEN=$(val LOAD_MAX_THEN)
  load_block_reason
}
[[ -z $(batch_load 1797422399) && $(batch_load 1797422400) == *"not under 150"* ]]; expect "the scheduled drop applies at its epoch" $?
go LOAD_MAX=110 LOAD_MAX_THEN=300 LOAD_MAX_FROM_S=1797422400
[[ $(batch_load bad) == *unreadable* ]]; expect "an invalid epoch cannot enable a scheduled increase" $?
for bad in LOAD_MAX=lots LOAD_MAX= START_AT_GB=low STOP_BELOW_GB=-1 HQ_MIN_FREE_GB=58.5 STATE_CAP_MB=0 "LOAD_MAX=1</string>" START_AT_GB=57 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=1; do
  go "$bad"
  if [[ $bad == LOAD_MAX= ]]; then [[ $rc = 0 && $(val LOAD_MAX) == 110 ]]; expect "an empty line takes the default" $?
  else [[ $rc = 2 && ! -e $P ]]; expect "refused: $bad" $?; fi
done
/bin/rm -rf -- "$T"
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
