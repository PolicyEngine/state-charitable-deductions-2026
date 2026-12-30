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
print "Filesystem 1024-blocks Used Available Capacity Mounted"; print "/dev/stub 1 1 ${DF_AVAIL_KIB:-0} 1% /"
exit ${DF_RC:-0}' > $T/bin/df && chmod +x $T/bin/df || { print -r -- "setup failed: stub df"; exit 2; }
check "stub df 64.498 GB holds a 64.5 line" "under line" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62986328; START_AT_GB=64.5 config_block_reason)"
check "stub df one KiB under the line (64.499999744 GB) holds it" "under line" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62988281; START_AT_GB=64.5 config_block_reason)"
check "stub df 64.500001 GB clears a 64.5 line" clear "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=62988282; START_AT_GB=64.5 config_block_reason)"
check "invalid load override blocks" "unreadable" "$(LOAD1_OVERRIDE=0invalid FREE_GB_OVERRIDE=80 config_block_reason)"
check "failed df with plausible free space holds" "unreadable" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=100000000 DF_RC=1; config_block_reason)"
check "df with trailing junk holds" "unreadable" "$(unset FREE_GB_OVERRIDE; export PATH=$T/bin:$PATH DF_AVAIL_KIB=100000000junk; config_block_reason)"
check "24:00 is not a clock reading" "unreadable" "$(NOW_HM=2400 FREE_GB_OVERRIDE=80 config_block_reason)"
check "a failed date with plausible HHMM holds" "unreadable" "$(unset NOW_HM; date() { print 2200; return 1; }; FREE_GB_OVERRIDE=80 config_block_reason)"
# gate_then.zsh, from a copy in the temp folder (so it reads the copy's out/STOP, never the
# checkout's): runs the command when everything is clear; otherwise exits 79 without running
# it and, when GATE_REFUSED_FILE is set, leaves that file.
unset GATE_REFUSED_FILE GATE_DEADLINE
# Dispatch uses the epoch for the window too. Pin ordinary starts to 06:00 UTC.
export NOW_S=1797400800
mkdir -p $T/gt/out && cp microcosm/{gate,gate_then,cutoff}.zsh $T/gt/ || { print -r -- "setup failed: gate_then copy"; exit 2; }
gt() { FREE_GB_OVERRIDE=80 zsh -f $T/gt/gate_then.zsh print ran 2>$T/gt.err; }
closed() {  # closed <name>: after a gt call, expects exit 79 and no command output
  [[ $rc == 79 && $got != *ran* ]] && print -r -- "ok   gate_then closed by $1 (rc $rc)" || { print -r -- "FAIL gate_then closed by $1: rc $rc, output '$got'"; fail=1; }
}
got=$(gt); rc=$?
check "gate_then runs the command when clear" "ran" "$got rc=$rc"; [ $rc = 0 ] || { print -r -- "FAIL gate_then clear rc $rc"; fail=1; }
got=$(LOAD1_OVERRIDE=200 gt); rc=$?; closed "load"
touch $HOLD; got=$(gt); rc=$?; rm $HOLD; closed "hold file"
got=$(NOW_S=1797395100 NOW_HM=0425 gt); rc=$?; closed "no-start window"
touch $T/gt/out/STOP; got=$(gt); rc=$?; rm $T/gt/out/STOP; closed "STOP file"
got=$(GATE_DEADLINE=1 gt); rc=$?; closed "a passed deadline"
got=$(GATE_DEADLINE=$(( NOW_S + 3600 )) gt); rc=$?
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
check "vm_stat free+inactive+speculative in GiB" "33.201309204" "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=$VMS mem_avail_gib)"
check "vm_stat missing a count reads empty" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=${VMS%%Pages speculative*} mem_avail_gib)"
check "vm_stat without a page size reads empty" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW=${VMS#*bytes)} mem_avail_gib)"
check "memory_pressure free percentage" "52" "$(unset MEM_FREE_PCT_OVERRIDE; MEMORY_PRESSURE_RAW=$'The system has 137438953472 (8388608 pages with a page size of 16384).\nSystem-wide memory free percentage: 52%' mem_free_pct)"
check "memory_pressure without the line reads empty" clear "$(unset MEM_FREE_PCT_OVERRIDE; MEMORY_PRESSURE_RAW='nothing here' mem_free_pct)"
check "memory 50% free clears" clear "$(MEM_FREE_PCT_OVERRIDE=50 MEM_AVAIL_GIB_OVERRIDE=1 FREE_GB_OVERRIDE=80 config_block_reason)"
check "memory 40 GiB available clears" clear "$(MEM_FREE_PCT_OVERRIDE=1 MEM_AVAIL_GIB_OVERRIDE=40 FREE_GB_OVERRIDE=80 config_block_reason)"
check "percent line off: 80% free doesn't clear" "memory 39.99 GiB available, under 40 GiB" "$(MEM_FREE_PCT_MIN=none MEM_FREE_PCT_OVERRIDE=80 MEM_AVAIL_GIB_OVERRIDE=39.99 FREE_GB_OVERRIDE=80 config_block_reason)"
check "percent line off: 40 GiB clears" clear "$(MEM_FREE_PCT_MIN=none MEM_FREE_PCT_OVERRIDE=1 MEM_AVAIL_GIB_OVERRIDE=40 FREE_GB_OVERRIDE=80 config_block_reason)"
# vms <free> <inactive> <speculative>: vm_stat text with 16 KiB pages. 2,621,440 pages are 40 GiB.
vms() { print -r -- "Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:      $1.
Pages inactive:  $2.
Pages speculative: $3."; }
mem() { (unset MEM_AVAIL_GIB_OVERRIDE; MEM_FREE_PCT_OVERRIDE=49 VM_STAT_RAW=$1 FREE_GB_OVERRIDE=80 config_block_reason); }
check "40 GiB exactly, from vm_stat text, clears" clear "$(mem "$(vms 621440 2000000 0)")"
check "one page short of 40 GiB holds" "39.999984741 GiB available" "$(mem "$(vms 621439 2000000 0)")"
check "two inactive counts and no speculative hold" "unreadable GiB" "$(mem "$(vms 100 1400000 0 | sed 's/speculative:/inactive:/; s/ 0\.$/ 1400000./')")"
check "a repeated count holds" "unreadable GiB" "$(mem "$(vms 100 1400000 1400000; print 'Pages free: 100.')")"
check "a count with trailing text holds" "unreadable GiB" "$(mem "$(vms 2621440 1 1x)")"
check "a count without its full stop holds" "unreadable GiB" "$(mem "$(vms 2621440 1 1 | sed 's/ 1\.$/ 1/')")"
check "a page size in other words holds" "unreadable GiB" "$(mem "$(vms 2621440 1 1 | sed 's/16384 bytes/16384 KB/')")"
conflict=$(vms 2621440 0 0 | sed 's/: (page size/: (page size of 4096 bytes) (page size/')
check "two page sizes in one vm_stat header hold the national start" "unreadable GiB" "$(MEM_FREE_PCT_MIN=none mem "$conflict")"
pct() { (unset MEM_FREE_PCT_OVERRIDE; MEMORY_PRESSURE_RAW=$1 mem_free_pct); }
for bad in '5%0' '50' '50%%' '-50%' '50 %' '101%' '1e2%' ''; do
  check "memory percentage '$bad' reads empty" clear "$(pct "System-wide memory free percentage: $bad")"
done
check "two percentage lines read empty" clear "$(pct $'System-wide memory free percentage: 60%\nSystem-wide memory free percentage: 60%')"
check "memory percentage 100% reads" "100" "$(pct 'System-wide memory free percentage: 100%')"
# Exercise the command readers independently of the host's pressure or sandbox permissions.
memory_pressure() { [[ $1 == -Q ]] && print 'System-wide memory free percentage: 72%'; }
vm_stat() { vms 2621440 0 0; }
check "memory_pressure command reads the percent" "72" "$(unset MEM_FREE_PCT_OVERRIDE; mem_free_pct)"
check "vm_stat command reads GiB" "40.000000000" "$(unset MEM_AVAIL_GIB_OVERRIDE; mem_avail_gib)"
# A later load line replaces the first from its second on.
later() { (export LOAD_MAX=300 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=1797422400 LOAD1_OVERRIDE=200 FREE_GB_OVERRIDE=80; NOW_S=$1; config_block_reason); }
check "load 200 clears the first line until the change" clear "$(later 1797422399)"
check "load 200 holds from the change" "load1 200 not under 150" "$(later 1797422400)"
check "load 200 holds when the clock can't be read" "unreadable" "$(now_s() { :; }; later 1)"
check "a bad epoch cannot activate a future increase" "unreadable" "$(NOW_S=bad LOAD_MAX=110 LOAD_MAX_THEN=300 LOAD_MAX_FROM_S=1797422400 LOAD1_OVERRIDE=200 FREE_GB_OVERRIDE=80 config_block_reason)"
# Readings that fail hold; none may clear.
check "unreadable free disk holds" "free disk '' or line '64.5' unreadable" "$(free_gb() { :; }; config_block_reason)"
check "an unreadable disk line holds" "unreadable" "$(START_AT_GB=low FREE_GB_OVERRIDE=80 config_block_reason)"
check "an unreadable load line holds" "not under" "$(LOAD_MAX=high FREE_GB_OVERRIDE=80 config_block_reason)"
check "an unreadable clock holds" "clock '' unreadable" "$(now_hm() { :; }; FREE_GB_OVERRIDE=80 config_block_reason)"
check "an unreadable clock holds a full write" "unreadable" "$(now_s() { :; }; FREE_GB_OVERRIDE=80 full_write_block_reason)"
check "a memory check that fails holds" "mem_block_reason failed" "$(mem_block_reason() { return 1; }; FREE_GB_OVERRIDE=80 config_block_reason)"
check "a missing memory check holds" "mem_block_reason failed" "$(unfunction mem_block_reason; FREE_GB_OVERRIDE=80 config_block_reason 2>/dev/null)"
check "memory under both lines holds" "under 50% and 40 GiB" "$(MEM_FREE_PCT_OVERRIDE=49.9 MEM_AVAIL_GIB_OVERRIDE=39.99 FREE_GB_OVERRIDE=80 config_block_reason)"
check "memory unreadable holds" "unreadable% free and unreadable GiB" "$(unset MEM_FREE_PCT_OVERRIDE MEM_AVAIL_GIB_OVERRIDE; MEMORY_PRESSURE_RAW='' VM_STAT_RAW='' FREE_GB_OVERRIDE=80 config_block_reason)"
check "one readable line is enough" clear "$(unset MEM_AVAIL_GIB_OVERRIDE; VM_STAT_RAW='' MEM_FREE_PCT_OVERRIDE=60 FREE_GB_OVERRIDE=80 config_block_reason)"
check "both memory commands read as numbers" clear "$(unset MEM_FREE_PCT_OVERRIDE MEM_AVAIL_GIB_OVERRIDE; MEM_FREE_PCT_MIN=0 MEM_AVAIL_GIB_MIN=0 FREE_GB_OVERRIDE=80 config_block_reason)"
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
[ -e $T/gt/out/STOP ] && { print -r -- "FAIL an impossible cutoff date touched STOP"; fail=1; }
no_stop() { [ -e $T/gt/out/STOP ] && { print -r -- "FAIL $1 touched STOP"; fail=1; rm -f $T/gt/out/STOP; } || print -r -- "ok   $1 leaves STOP absent"; }
print 2026-02-30T06:00:00Z > $T/gt/out/NO_START_AFTER
got=$(NOW_S=1900000000 gt); rc=$?; closed "February 30 as the cutoff"; no_stop "February 30 as the cutoff"
print '2026-12-16 T06:00:00Z' > $T/gt/out/NO_START_AFTER
got=$(NOW_S=1900000000 gt); rc=$?; closed "a cutoff with a space in it"; no_stop "a cutoff with a space in it"
print '2026-12-16T06:00:00Z\n2026-12-17T06:00:00Z' > $T/gt/out/NO_START_AFTER
got=$(NOW_S=1900000000 gt); rc=$?; closed "a cutoff file of two lines"; no_stop "a cutoff file of two lines"
: > $T/gt/out/NO_START_AFTER
got=$(NOW_S=1900000000 gt); rc=$?; closed "an empty cutoff file"; no_stop "an empty cutoff file"
print 2026-12-16T06:00:00Z > $T/gt/out/NO_START_AFTER
# Each wall-clock read advances one second, even a separate HHMM or log timestamp.
# Parsing the cutoff and formatting an explicit epoch do not read the clock.
cat > $T/bin/date <<'EOF' || exit 2
#!/bin/zsh -f
case "$*" in
  "-j -u -f "*)
    print parse >> "$TRACE"
    # Reproduce the old final cutoff check, after the load was sampled.
    if [[ $ADVANCE_AT == cutoff ]] && grep -q '^load$' "$TRACE"; then
      print "$TRANSITION" > "$CLOCK"
    fi
    exec /bin/date "$@" ;;
  "-u -r "*) exec /bin/date "$@" ;;
esac
print clock >> "$TRACE"
n=$(<"$CLOCK")
[[ $n == <-> ]] || exit 1
[[ -n $ADVANCE_AT ]] || print $(( n + 1 )) > "$CLOCK"
if [[ "$*" == "+%s" ]]; then print "$n"; else /bin/date -u -r "$n" "${@[-1]}"; fi
exit ${DATE_RC:-0}
EOF
chmod +x $T/bin/date || exit 2
cat >> $T/gt/gate.zsh <<'EOF' || exit 2
free_gb() { print disk >> "$TRACE"; print 80; }
load1() { print load >> "$TRACE"; print 200; }
mem_free_pct() { print percent >> "$TRACE"; print 80; }
mem_avail_gib() {
  print memory >> "$TRACE"
  [[ $ADVANCE_AT == memory ]] && print "$TRANSITION" > "$CLOCK"
  print 80
}
EOF
clocked() {
  print -r -- "$1" > $T/clock
  : > $T/trace
  (unset NOW_S NOW_HM
   export PATH=$T/bin:$PATH CLOCK=$T/clock TRACE=$T/trace
   export LOAD_MAX=300 LOAD_MAX_THEN=150 LOAD_MAX_FROM_S=$2 GATE_DEADLINE=$3
   gt)
}
# Keep all four rules active. Isolate each transition with the other limits in
# the future. A second read (even at the final cutoff) would move T-1 to T.
for rule in load window cutoff deadline; do
  boundary=1797400800  # 06:00 UTC
  drop=1797404400 deadline=1797404400
  print 2026-12-16T07:00:00Z > $T/gt/out/NO_START_AFTER
  case $rule in
    load) drop=$boundary ;;
    window) boundary=1797395100 ;;  # 04:25 UTC
    cutoff) print 2026-12-16T06:00:00Z > $T/gt/out/NO_START_AFTER ;;
    deadline) deadline=$boundary ;;
  esac
  for offset in -1 0; do
    got=$(clocked $(( boundary + offset )) $drop $deadline); rc=$?
    trace=("${(@f)$(<$T/trace)}")
    if [[ $trace[-1] == clock && ${(j: :)${(o)trace}} == "clock disk load memory parse percent" ]]; then
      print -r -- "ok   $rule offset $offset reads the clock once after all probes"
    else
      print -r -- "FAIL $rule offset $offset probe order or clock count: $trace"; fail=1
    fi
    if (( offset == 0 )); then
      closed "$rule at the boundary"
    elif [[ $rc == 0 && $got == ran ]]; then
      print -r -- "ok   runs one second before $rule"
    else
      print -r -- "FAIL one second before $rule: rc $rc, output '$got'"; fail=1
    fi
    if [[ $rule == cutoff && $offset == 0 ]]; then
      [ -e $T/gt/out/STOP ] || { print "FAIL cutoff did not touch STOP"; fail=1; }
      rm -f $T/gt/out/STOP
    else
      no_stop "$rule offset $offset"
    fi
  done
done
# Hold the clock at T-1 until a specific slow probe crosses T. Both old load
# checks preceded the last cutoff parse, so they used to miss that transition.
print 2026-12-16T07:00:00Z > $T/gt/out/NO_START_AFTER
for probe in memory cutoff; do
  got=$(ADVANCE_AT=$probe TRANSITION=1797400800 clocked 1797400799 1797400800 1797404400); rc=$?
  closed "a load limit that drops during the $probe check"
  got=$(ADVANCE_AT=$probe TRANSITION=1797395100 clocked 1797395099 1797404400 1797404400); rc=$?
  closed "04:24 becoming 04:25 during the $probe check"
done
print 2026-12-16T06:00:00Z > $T/gt/out/NO_START_AFTER
got=$(DATE_RC=1 clocked 1797400799 1797404400 1797404400); rc=$?; closed "failed date printing a pre-cutoff epoch"; no_stop "failed date"
got=$(clocked "" 1797404400 1797404400); rc=$?; closed "a clock that can't be read"; no_stop "a clock that can't be read"
# A broken gate always refuses. Only a passed cutoff should end the batch.
broken_gate() {
  local when epoch want stop marker got rc
  for when in before after; do
    if [[ $when == before ]]; then epoch=1797400799 want=absent; else epoch=1797400900 want=present; fi
    rm -f $T/gt/out/STOP $T/refused || exit 2
    got=$(NOW_S=$epoch GATE_REFUSED_FILE=$T/refused gt); rc=$?
    stop=absent marker=absent
    [[ -e $T/gt/out/STOP ]] && stop=present
    [[ -f $T/refused ]] && marker=present
    if [[ $rc == 79 && -z $got && $marker == present && $stop == $want ]]; then
      print -r -- "ok   $1 $when the cutoff (rc $rc, STOP $stop)"
    else
      print -r -- "FAIL $1 $when the cutoff: rc $rc, output '$got', refusal marker $marker, STOP $stop (want $want)"
      fail=1
    fi
  done
  rm -f $T/gt/out/STOP $T/refused || exit 2
}
for code in 1 0 79; do
  print -r -- "exit $code" > $T/gt/gate.zsh || exit 2
  broken_gate "gate.zsh exiting $code"
done
print -r -- 'config_probe_reason() {' > $T/gt/gate.zsh || exit 2
broken_gate "gate.zsh with a parse error"
rm $T/gt/gate.zsh || exit 2
broken_gate "missing gate.zsh"
for check in config_probe_reason ask; do
  cp microcosm/gate.zsh $T/gt/ || exit 2
  print -r -- "$check() { return 1; }" >> $T/gt/gate.zsh || exit 2
  broken_gate "gate.zsh's $check returning 1"
done
cp microcosm/gate.zsh $T/gt/ || exit 2
print -r -- 'window_block_reason() { exit 0; }' >> $T/gt/gate.zsh || exit 2
broken_gate "window_block_reason exiting 0"
for check in mem_block_reason config_disk_reason file_block_reason; do
  cp microcosm/gate.zsh $T/gt/ || exit 2
  print -r -- "$check() { exit 0; }" >> $T/gt/gate.zsh || exit 2
  broken_gate "$check exiting 0"
done
cp microcosm/gate.zsh $T/gt/ || exit 2
print -r -- 'ask() { return 1; }' >> $T/gt/cutoff.zsh || exit 2
broken_gate "ask itself failing"
rm -f $T/gt/out/NO_START_AFTER
got=$(LOAD1_OVERRIDE=200 gt); rc=$?; closed "ask itself failing at high load"
cp microcosm/cutoff.zsh $T/gt/ || exit 2
# A dangling link into a missing directory makes the STOP write fail even as root.
print 2026-12-16T06:00:00Z > $T/gt/out/NO_START_AFTER || exit 2
ln -s $T/missing/STOP $T/gt/out/STOP || exit 2
got=$(NOW_S=1797400900 gt); rc=$?
err=$(<$T/gt.err)
if [[ $rc == 79 && -z $got && ! -e $T/gt/out/STOP && $err == *"could not touch STOP"* && $err != *"touched STOP"* ]]; then
  print "ok   an unwritable STOP refuses and reports the failed write"
else
  print -r -- "FAIL unwritable STOP: rc $rc, output '$got', error '$err'"; fail=1
fi
rm $T/gt/out/STOP $T/gt/out/NO_START_AFTER || exit 2
# A gate.zsh that fails to load must refuse, never run the command ungated.
print -r -- 'config_probe_reason() {' > $T/gt/gate.zsh
got=$(GATE_REFUSED_FILE=$T/refused gt); rc=$?; closed "a gate.zsh that fails to load"
[ -e $T/refused ] && print -r -- "ok   a broken gate.zsh leaves the refusal file" || { print -r -- "FAIL broken gate.zsh left no refusal file"; fail=1; }
: > $T/gt/gate.zsh; rm -f $T/refused
got=$(gt); rc=$?; closed "a gate.zsh without config_probe_reason"
print -r -- 'config_probe_reason() { :; }
return 1' > $T/gt/gate.zsh
got=$(gt); rc=$?; closed "a gate.zsh that defines a clear gate, then fails"
print -r -- 'config_probe_reason() { return 1; }' > $T/gt/gate.zsh
got=$(gt); rc=$?; closed "a gate that fails without a reason"
print -r -- 'config_probe_reason() { :; }
load1() { print 10; }
load_block_reason() { :; }
window_block_reason() { :; }' > $T/gt/gate.zsh
got=$(gt); rc=$?; check "the stub gate clears when it loads whole" "ran" "$got rc=$rc"
rm $T/gt/gate.zsh; got=$(gt); rc=$?; closed "a missing gate.zsh"
print -r -- 'config_probe_reason() { :; }' > $T/gt/gate.zsh
print -r -- 'cutoff_reason() {' > $T/gt/cutoff.zsh; got=$(gt); rc=$?; closed "a cutoff.zsh that fails to load"
: > $T/gt/cutoff.zsh; got=$(gt); rc=$?; closed "an empty cutoff.zsh"
rm $T/gt/cutoff.zsh; got=$(gt); rc=$?; closed "a missing cutoff.zsh"
rm -r $T
(( fail )) && { print "FAILED"; exit 1; } || print "all passed"
