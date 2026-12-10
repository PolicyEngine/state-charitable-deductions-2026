#!/bin/zsh
# Tests for microcosm/gate.zsh, fed data only: fixture files in a temp folder, and the
# FREE_GB_OVERRIDE / LOAD1_OVERRIDE / LOADAVG_RAW / NOW_HM / NOW_S overrides. Never reads or touches the real
# fleet-ops files. usage: zsh microcosm/test_gate.zsh
cd "${0:A:h}/.."
T=$(mktemp -d "${TMPDIR:-/tmp}/gate-test.XXXXXX") && [ -d "$T" ] && [ "$T" != / ] || { print -r -- "setup failed: no temp folder"; exit 2; }
export WS=$T/WRITE_STOP MARGIN_FILE=$T/fleet-margin-gb HOLD=$T/HOLD LOAD1_OVERRIDE=10.00
source microcosm/gate.zsh
fail=0
check() {  # check <name> <expected: block|clear|hold-text> <actual reason>
  local name=$1 want=$2 got=$3 ok=0
  case $want in
    clear) [ -z "$got" ] && ok=1 ;;
    block) [ -n "$got" ] && ok=1 ;;
    *) [[ $got == *$want* ]] && ok=1 ;;
  esac
  if (( ok )); then print -r -- "ok   $name ($got)"; else print -r -- "FAIL $name: want $want, got '$got'"; fail=1; fi
}
print 3.82 > $MARGIN_FILE
mt=$(stat -f %m $MARGIN_FILE)
export NOW_S=$(( mt + 60 )) NOW_HM=2200
check "line value" "69.67" "$(full_write_line)"
FREE_GB_OVERRIDE=69.66 check "free just under line" block "$(FREE_GB_OVERRIDE=69.66 full_write_block_reason)"
check "free at line" clear "$(FREE_GB_OVERRIDE=69.67 full_write_block_reason)"
check "margin 2h old exactly" clear "$(NOW_S=$(( mt + 7200 )) FREE_GB_OVERRIDE=80 full_write_block_reason)"
check "margin over 2h old" "s old" "$(NOW_S=$(( mt + 7201 )) FREE_GB_OVERRIDE=80 full_write_block_reason)"
print abc > $MARGIN_FILE; check "margin not a number" "not a number" "$(FREE_GB_OVERRIDE=80 NOW_S=$(( $(stat -f %m $MARGIN_FILE) + 1 )) full_write_block_reason)"
rm $MARGIN_FILE; check "margin missing" "missing" "$(FREE_GB_OVERRIDE=80 full_write_block_reason)"
print 3.82 > $MARGIN_FILE; export NOW_S=$(( $(stat -f %m $MARGIN_FILE) + 1 ))
for hm in 0025 0030 0035 0425 0435 0825 0830 0835 1625 1635; do
  check "window $hm" "no-start window" "$(NOW_HM=$hm FREE_GB_OVERRIDE=80 full_write_block_reason)"
  check "config window $hm" "no-start window" "$(NOW_HM=$hm FREE_GB_OVERRIDE=80 config_block_reason)"
done
for hm in 0024 0036 0424 0436 0824 0836 1624 1636 2359 0000; do
  check "outside window $hm" clear "$(NOW_HM=$hm FREE_GB_OVERRIDE=80 full_write_block_reason)"
done
touch $WS; check "WRITE_STOP up" "WRITE_STOP" "$(FREE_GB_OVERRIDE=80 full_write_block_reason)"
check "config WRITE_STOP up" "WRITE_STOP" "$(FREE_GB_OVERRIDE=80 config_block_reason)"; rm $WS
touch $HOLD; check "hold file" "hold file" "$(FREE_GB_OVERRIDE=80 full_write_block_reason)"
check "config hold file" "hold file" "$(FREE_GB_OVERRIDE=80 config_block_reason)"; rm $HOLD
check "config under 64.5" block "$(FREE_GB_OVERRIDE=64.49 config_block_reason)"
check "config at 64.5" clear "$(FREE_GB_OVERRIDE=64.5 config_block_reason)"
check "config load just under 110" clear "$(LOAD1_OVERRIDE=109.99 FREE_GB_OVERRIDE=80 config_block_reason)"
check "config load at 110" "load1 110" "$(LOAD1_OVERRIDE=110 FREE_GB_OVERRIDE=80 config_block_reason)"
check "config load over 110" "not under" "$(LOAD1_OVERRIDE=152.3 FREE_GB_OVERRIDE=80 config_block_reason)"
check "load1 takes the one-minute field" "1.50" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 1.50 2.50 3.50 }' load1)"
check "load just under 110 from sysctl text" clear "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 109.99 150.00 150.00 }' FREE_GB_OVERRIDE=80 config_block_reason)"
check "5- and 15-minute loads don't count" clear "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 20.00 200.00 300.00 }' FREE_GB_OVERRIDE=80 config_block_reason)"
check "one-minute load over 110 from sysctl text" "load1 120.00 not under" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 120.00 20.00 20.00 }' FREE_GB_OVERRIDE=80 config_block_reason)"
check "failed load read blocks" "unreadable" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='' FREE_GB_OVERRIDE=80 config_block_reason)"
check "malformed load read blocks" "unreadable" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='load: high' FREE_GB_OVERRIDE=80 config_block_reason)"
check "truncated load read blocks" "unreadable" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 0.00' FREE_GB_OVERRIDE=80 config_block_reason)"
check "failed sysctl blocks despite good-looking output" "unreadable" "$(unset LOAD1_OVERRIDE; LOADAVG_RAW='{ 1.00 1.00 1.00 }' LOADAVG_RC=1 FREE_GB_OVERRIDE=80 config_block_reason)"
# A stub sysctl on PATH exercises the real read: valid output with exit 1 must hold the start.
mkdir -p $T/bin; print -r -- '#!/bin/zsh -f
print -r -- "{ 1.00 1.00 1.00 }"; exit ${SYSCTL_RC:-0}' > $T/bin/sysctl && chmod +x $T/bin/sysctl || { print -r -- "setup failed: stub sysctl"; exit 2; }
check "stub sysctl exit 0 reads clear" clear "$(unset LOAD1_OVERRIDE LOADAVG_RAW; export PATH=$T/bin:$PATH SYSCTL_RC=0; FREE_GB_OVERRIDE=80 config_block_reason)"
check "stub sysctl exit 1 holds the start" "unreadable" "$(unset LOAD1_OVERRIDE LOADAVG_RAW; export PATH=$T/bin:$PATH SYSCTL_RC=1; FREE_GB_OVERRIDE=80 config_block_reason)"
check "invalid load override blocks" "unreadable" "$(LOAD1_OVERRIDE=0invalid FREE_GB_OVERRIDE=80 config_block_reason)"
check "real load reads as a number" clear "$(unset LOAD1_OVERRIDE LOADAVG_RAW; LOAD_MAX=100000 FREE_GB_OVERRIDE=80 config_block_reason)"
# gate_then.zsh: runs the command when the gate is clear; exits 79 without running it when closed.
got=$(FREE_GB_OVERRIDE=80 zsh -f microcosm/gate_then.zsh print ran 2>/dev/null); rc=$?
check "gate_then runs the command when clear" "ran" "$got rc=$rc"; [ $rc = 0 ] || { print -r -- "FAIL gate_then clear rc $rc"; fail=1; }
got=$(LOAD1_OVERRIDE=200 FREE_GB_OVERRIDE=80 zsh -f microcosm/gate_then.zsh print ran 2>/dev/null); rc=$?
[[ $rc == 79 && $got != *ran* ]] && print -r -- "ok   gate_then closed by load (rc $rc)" || { print -r -- "FAIL gate_then closed by load: rc $rc, output '$got'"; fail=1; }
touch $HOLD; got=$(FREE_GB_OVERRIDE=80 zsh -f microcosm/gate_then.zsh print ran 2>/dev/null); rc=$?; rm $HOLD
[[ $rc == 79 && $got != *ran* ]] && print -r -- "ok   gate_then closed by hold file (rc $rc)" || { print -r -- "FAIL gate_then closed by hold file: rc $rc, output '$got'"; fail=1; }
got=$(NOW_HM=1630 FREE_GB_OVERRIDE=80 zsh -f microcosm/gate_then.zsh print ran 2>/dev/null); rc=$?
[[ $rc == 79 && $got != *ran* ]] && print -r -- "ok   gate_then closed by no-start window (rc $rc)" || { print -r -- "FAIL gate_then closed by window: rc $rc, output '$got'"; fail=1; }
rm -r $T
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
