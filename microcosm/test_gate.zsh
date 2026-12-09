#!/bin/zsh
# Tests for microcosm/gate.zsh, fed data only: fixture files in a temp folder, and the
# FREE_GB_OVERRIDE / NOW_HM / NOW_S overrides. Never reads or touches the real
# fleet-ops files. usage: zsh microcosm/test_gate.zsh
cd "${0:A:h}/.."
T=$(mktemp -d "${TMPDIR:-/tmp}/gate-test.XXXXXX")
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
check "real load reads as a number" clear "$(unset LOAD1_OVERRIDE; LOAD_MAX=100000 FREE_GB_OVERRIDE=80 config_block_reason)"
rm -r $T
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
