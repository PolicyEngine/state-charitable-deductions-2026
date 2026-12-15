#!/bin/zsh
# Tests for microcosm/gate.zsh, fed data only: fixture files in a temp folder, and the
# FREE_GB_OVERRIDE / LOAD1_OVERRIDE / LOADAVG_RAW / NOW_HM / NOW_S overrides. Never reads or touches the real
# fleet-ops files. usage: zsh microcosm/test_gate.zsh
cd "${0:A:h}/.."
T=$(mktemp -d "${TMPDIR:-/tmp}/gate-test.XXXXXX") && [ -d "$T" ] && [ "$T" != / ] || { print -r -- "setup failed: no temp folder"; exit 2; }
export WS=$T/WRITE_STOP MARGIN_FILE=$T/fleet-margin-gb HOLD=$T/HOLD LOAD1_OVERRIDE=10.00 MEM_FREE_PCT_OVERRIDE=80 MEM_AVAIL_GIB_OVERRIDE=80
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
# A stub df on PATH exercises the real disk read: 62986328 KiB is 64.497999872 GB, which must
# hold a 64.5 line (rounding it to 64.50 would pass it), and 62988282 KiB (64.500000768) clears.
print -r -- '#!/bin/zsh -f
print "Filesystem 1024-blocks Used Available Capacity Mounted"; print "/dev/stub 1 1 ${DF_AVAIL_KIB:-0} 1% /"' > $T/bin/df && chmod +x $T/bin/df || { print -r -- "setup failed: stub df"; exit 2; }
check "stub df 64.498 GB holds a 64.5 line" "under line" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62986328; START_AT_GB=64.5 config_block_reason)"
check "stub df one KiB under the line (64.499999744 GB) holds it" "under line" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62988281; START_AT_GB=64.5 config_block_reason)"
check "stub df 64.500001 GB clears a 64.5 line" clear "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62988282; START_AT_GB=64.5 config_block_reason)"
check "invalid load override blocks" "unreadable" "$(LOAD1_OVERRIDE=0invalid FREE_GB_OVERRIDE=80 config_block_reason)"
check "real load reads as a number" clear "$(unset LOAD1_OVERRIDE LOADAVG_RAW; LOAD_MAX=100000 FREE_GB_OVERRIDE=80 config_block_reason)"
# gate_then.zsh, from a copy in the temp folder (so it reads the copy's out/STOP, never the
# checkout's): runs the command when everything is clear; otherwise exits 79 without running
# it and, when GATE_REFUSED_FILE is set, leaves that file.
unset GATE_REFUSED_FILE GATE_DEADLINE
mkdir -p $T/gt/out && cp microcosm/gate.zsh microcosm/gate_then.zsh $T/gt/ || { print -r -- "setup failed: gate_then copy"; exit 2; }
gt() { FREE_GB_OVERRIDE=80 zsh -f $T/gt/gate_then.zsh print ran 2>/dev/null; }
closed() {  # closed <name>: after a gt call, expects exit 79 and no command output
  [[ $rc == 79 && $got != *ran* ]] && print -r -- "ok   gate_then closed by $1 (rc $rc)" || { print -r -- "FAIL gate_then closed by $1: rc $rc, output '$got'"; fail=1; }
}
got=$(gt); rc=$?
check "gate_then runs the command when clear" "ran" "$got rc=$rc"; [ $rc = 0 ] || { print -r -- "FAIL gate_then clear rc $rc"; fail=1; }
got=$(LOAD1_OVERRIDE=200 gt); rc=$?; closed "load"
touch $HOLD; got=$(gt); rc=$?; rm $HOLD; closed "hold file"
got=$(NOW_HM=1630 gt); rc=$?; closed "no-start window"
touch $T/gt/out/STOP; got=$(gt); rc=$?; rm $T/gt/out/STOP; closed "STOP file"
got=$(GATE_DEADLINE=1 gt); rc=$?; closed "a passed deadline"
got=$(GATE_DEADLINE=$(( $(date +%s) + 3600 )) gt); rc=$?
check "gate_then runs the command before its deadline" "ran" "$got rc=$rc"
got=$(GATE_REFUSED_FILE=$T/refused LOAD1_OVERRIDE=200 gt); rc=$?
[[ $rc == 79 && -e $T/refused ]] && print -r -- "ok   gate_then leaves the refusal file when closed" || { print -r -- "FAIL gate_then refusal file: rc $rc"; fail=1; }
rm -f $T/refused; got=$(GATE_REFUSED_FILE=$T/refused gt); rc=$?
[[ $rc == 0 && ! -e $T/refused ]] && print -r -- "ok   gate_then leaves no refusal file when clear" || { print -r -- "FAIL gate_then refusal file when clear: rc $rc"; fail=1; }
# Memory line: either 50% free or 40 GiB available lets a configuration start.
VMS='Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                                    10261.
Pages active:                                2166801.
Pages inactive:                              2162188.
Pages speculative:                              3432.'
check "vm_stat free+inactive+speculative in GiB" "33.20" "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=$VMS mem_avail_gib)"
check "vm_stat missing a count reads empty" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=${VMS%%Pages speculative*} mem_avail_gib)"
check "vm_stat without a page size reads empty" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=${VMS#*bytes)} mem_avail_gib)"
check "memory_pressure free percentage" "52" "$(unset MEM_FREE_PCT_OVERRIDE; MEMORY_PRESSURE_RAW=$'The system has 137438953472 (8388608 pages with a page size of 16384).\nSystem-wide memory free percentage: 52%' mem_free_pct)"
check "memory_pressure without the line reads empty" clear "$(unset MEM_FREE_PCT_OVERRIDE; MEMORY_PRESSURE_RAW='nothing here' mem_free_pct)"
check "memory 50% free clears" clear "$(MEM_FREE_PCT_OVERRIDE=50 MEM_AVAIL_GIB_OVERRIDE=1 FREE_GB_OVERRIDE=80 config_block_reason)"
check "memory 40 GiB available clears" clear "$(MEM_FREE_PCT_OVERRIDE=1 MEM_AVAIL_GIB_OVERRIDE=40 FREE_GB_OVERRIDE=80 config_block_reason)"
check "percent line off: 80% free doesn't clear" "memory 39.99 GiB available, under 40 GiB" "$(MEM_FREE_PCT_MIN=none MEM_FREE_PCT_OVERRIDE=80 MEM_AVAIL_GIB_OVERRIDE=39.99 FREE_GB_OVERRIDE=80 config_block_reason)"
check "percent line off: 40 GiB clears" clear "$(MEM_FREE_PCT_MIN=none MEM_FREE_PCT_OVERRIDE=1 MEM_AVAIL_GIB_OVERRIDE=40 FREE_GB_OVERRIDE=80 config_block_reason)"
check "memory under both lines holds" "under 50% and 40 GiB" "$(MEM_FREE_PCT_OVERRIDE=49.9 MEM_AVAIL_GIB_OVERRIDE=39.99 FREE_GB_OVERRIDE=80 config_block_reason)"
check "memory unreadable holds" "unreadable% free and unreadable GiB" "$(unset MEM_FREE_PCT_OVERRIDE MEM_AVAIL_GIB_OVERRIDE; MEMORY_PRESSURE_RAW='' VM_STAT_RAW='' FREE_GB_OVERRIDE=80 config_block_reason)"
check "one readable line is enough" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW='' MEM_FREE_PCT_OVERRIDE=60 FREE_GB_OVERRIDE=80 config_block_reason)"
check "real memory reads as numbers" clear "$(unset MEM_FREE_PCT_OVERRIDE MEM_AVAIL_GIB_OVERRIDE; MEM_FREE_PCT_MIN=0 MEM_AVAIL_GIB_MIN=0 FREE_GB_OVERRIDE=80 config_block_reason)"
got=$(MEM_FREE_PCT_OVERRIDE=10 MEM_AVAIL_GIB_OVERRIDE=10 gt); rc=$?; closed "memory"
# Batch cutoff in out/NO_START_AFTER: past it, gate_then touches STOP and refuses; before it, runs.
print 2026-12-16T06:00:00Z > $T/gt/out/NO_START_AFTER
got=$(NOW_S=1797400799 gt); rc=$?
check "gate_then runs a second before the cutoff" "ran" "$got rc=$rc"; [ -e $T/gt/out/STOP ] && { print -r -- "FAIL STOP touched before the cutoff"; fail=1; }
got=$(NOW_S=1797400800 gt); rc=$?; closed "the cutoff"
[ -e $T/gt/out/STOP ] && print -r -- "ok   gate_then touches STOP at the cutoff" || { print -r -- "FAIL gate_then left no STOP at the cutoff"; fail=1; }
rm -f $T/gt/out/STOP
got=$(NOW_S=1797400800 MEM_FREE_PCT_OVERRIDE=1 MEM_AVAIL_GIB_OVERRIDE=1 gt); rc=$?; closed "the cutoff with memory short too"
[ -e $T/gt/out/STOP ] && print -r -- "ok   the cutoff touches STOP even when memory also holds" || { print -r -- "FAIL cutoff with memory short left no STOP"; fail=1; }
rm -f $T/gt/out/STOP
print 2026-12-16 06:00 > $T/gt/out/NO_START_AFTER
got=$(gt); rc=$?; closed "an unreadable cutoff"
[ -e $T/gt/out/STOP ] && { print -r -- "FAIL an unreadable cutoff touched STOP"; fail=1; } || print -r -- "ok   an unreadable cutoff holds without STOP"
print 2026-13-45T99:00:00Z > $T/gt/out/NO_START_AFTER
got=$(gt); rc=$?; closed "an impossible cutoff date"
rm -f $T/gt/out/NO_START_AFTER $T/gt/out/STOP
# A gate.zsh that fails to load must refuse, never run the command ungated.
print -r -- 'config_block_reason() {' > $T/gt/gate.zsh
got=$(GATE_REFUSED_FILE=$T/refused gt); rc=$?; closed "a gate.zsh that fails to load"
[ -e $T/refused ] && print -r -- "ok   a broken gate.zsh leaves the refusal file" || { print -r -- "FAIL broken gate.zsh left no refusal file"; fail=1; }
: > $T/gt/gate.zsh; rm -f $T/refused
got=$(gt); rc=$?; closed "a gate.zsh without config_block_reason"
rm -r $T
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
