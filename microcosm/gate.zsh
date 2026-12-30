# Disk and timing gate shared by run_grid.sh and rerun_2157.sh (sourced, not run).
# Fleet ops' lines (~/reviews/fleet-ops/fleet-margin.md and their notes of 2026-12-01):
#   - WRITE_STOP: only its existence is read; never touch that name.
#   - No start inside 00:25-00:35, 04:25-04:35, 08:25-08:35 or 16:25-16:35Z.
#   - A grid configuration starts only while the one-minute load average is under
#     LOAD_MAX (110), the line local_start uses (Fleet ops, 2026-12-09). launch_grid.sh
#     passes on a LOAD_MAX set for one batch, and a LOAD_MAX_THEN that replaces it from the
#     epoch second LOAD_MAX_FROM_S.
#   - A full write starts only at free >= 63.0 + fleet-margin-gb + its own peak,
#     plus 0.35 kept for Fiscal Lab's A2. The margin file is read at every check;
#     a missing, unreadable, non-numeric or over-2-hour-old file holds the start.
#   - A grid configuration also starts only with at least MEM_FREE_PCT_MIN (50) percent of
#     memory free, as memory_pressure -Q reports it, or at least MEM_AVAIL_GIB_MIN (40) GiB
#     available (free + inactive + speculative pages, as heavy_run.sh counts them); when
#     neither reads as a number, the start holds (Fleet ops, 2026-12-15).
#     MEM_FREE_PCT_MIN=none drops the percent line, so only the GiB line can clear it:
#     run_grid.sh sets that for the national configurations (actual-*),
#     since percent free overstates the room when the compressor holds much of memory.
#     run_grid.sh sources this file once, so a batch started before this line checks it only
#     in gate_then.zsh, which sources the file afresh when each heavy slot comes.
#   - Every comparison clears a start only when both sides read as plain numbers; a reading
#     that fails, or holds anything else, holds the start.
# Overrides for tests only: MEM_FREE_PCT_OVERRIDE, MEM_AVAIL_GIB_OVERRIDE, VM_STAT_RAW,
# MEMORY_PRESSURE_RAW (what those commands print), FREE_GB_OVERRIDE, LOAD1_OVERRIDE, LOADAVG_RAW (what sysctl -n vm.loadavg
# prints, e.g. "{ 1.50 2.50 3.50 }"), LOADAVG_RC (that command's exit status, default 0),
# NOW_HM (HHMM UTC), NOW_S (epoch).
WS=${WS:-$HOME/reviews/fleet-ops/WRITE_STOP}
MARGIN_FILE=${MARGIN_FILE:-$HOME/reviews/fleet-ops/fleet-margin-gb}
# Free disk in GB (1e9 bytes), exact to the byte (nine decimals). df counts whole KiB, so this
# never reads above grid.py's own figure, and the gate never passes a configuration that grid.py
# would refuse at the same moment.
free_gb() {
  if [ -n "${FREE_GB_OVERRIDE:-}" ]; then print -r -- "$FREE_GB_OVERRIDE"; return; fi
  local raw
  raw=$(df -k ~) || return 1
  print -r -- "$raw" | awk 'END { if (NR < 2 || $4 !~ /^[0-9]+$/) exit 1
                                  printf "%.9f", $4*1024/1e9 }'
}
# The one-minute load average from sysctl's "{ 1m 5m 15m }". Empty when sysctl fails or
# prints anything else, which config_block_reason treats as a hold.
load1() {
  if [ -n "${LOAD1_OVERRIDE:-}" ]; then print -r -- "$LOAD1_OVERRIDE"; return; fi
  local raw rc
  if (( ${+LOADAVG_RAW} )); then raw=$LOADAVG_RAW; rc=${LOADAVG_RC:-0}
  else raw=$(sysctl -n vm.loadavg 2>/dev/null); rc=$?; fi
  [ "$rc" = 0 ] || return 0
  [[ $raw == '{ '<->.<->' '<->.<->' '<->.<->' }'(' '|) ]] || return 0
  print -r -- "$raw" | awk '{print $2}'
}
# num <text>...: true when every argument is a plain decimal number. zsh compares them itself,
# so a fork that fails under memory pressure can't turn a hold into a clear.
num() { local v; for v in "$@"; do [[ $v == <->(.<->|) ]] || return 1; done; }
at_least() { num "$1" "$2" && (( $1 >= $2 )); }
under() { num "$1" "$2" && (( $1 < $2 )); }
# Percent of memory free, from memory_pressure -Q; empty unless exactly one whole line states a
# percentage from 0 to 100.
mem_free_pct() {
  if [ -n "${MEM_FREE_PCT_OVERRIDE:-}" ]; then print -r -- "$MEM_FREE_PCT_OVERRIDE"; return; fi
  local raw
  if (( ${+MEMORY_PRESSURE_RAW} )); then raw=$MEMORY_PRESSURE_RAW; else raw=$(memory_pressure -Q 2>/dev/null) || return 0; fi
  print -r -- "$raw" | awk '
    /memory free percentage/ { n++; if ($0 !~ /^System-wide memory free percentage: [0-9]+%$/) bad = 1; v = $NF; sub(/%$/, "", v) }
    END { if (n == 1 && !bad && v + 0 <= 100) print v }'
}
# GiB available: free + inactive + speculative pages times the page size vm_stat states, to nine
# decimals, so one page under a line reads under it. Empty unless the page size and each of the
# three counts appear once, each on a whole line.
mem_avail_gib() {
  if [ -n "${MEM_AVAIL_GIB_OVERRIDE:-}" ]; then print -r -- "$MEM_AVAIL_GIB_OVERRIDE"; return; fi
  local raw
  if (( ${+VM_STAT_RAW} )); then raw=$VM_STAT_RAW; else raw=$(vm_stat 2>/dev/null) || return 0; fi
  print -r -- "$raw" | awk '
    /page size of/ { h++; if ($0 !~ /^Mach Virtual Memory Statistics: \(page size of [0-9]+ bytes\)$/) bad = 1; ps = $(NF - 1) }
    /^Pages (free|inactive|speculative)/ {
      if ($0 !~ /^Pages (free|inactive|speculative): +[0-9]+\.$/) bad = 1
      c[$2]++; v = $NF; sub(/\.$/, "", v); s += v }
    END { if (!bad && h == 1 && ps > 0 && c["free:"] == 1 && c["inactive:"] == 1 && c["speculative:"] == 1)
            printf "%.9f", s * ps / 1073741824 }'
}
# Why memory holds a grid configuration (empty when either line is met).
mem_block_reason() {
  local p a pmin=${MEM_FREE_PCT_MIN:-50} amin=${MEM_AVAIL_GIB_MIN:-40}
  p=$(mem_free_pct); a=$(mem_avail_gib)
  [[ $pmin != none ]] && at_least "$p" "$pmin" && return 0
  at_least "$a" "$amin" && return 0
  if [[ $pmin == none ]]; then print -r -- "memory ${a:-unreadable} GiB available, under ${amin} GiB"; return 0; fi
  print -r -- "memory ${p:-unreadable}% free and ${a:-unreadable} GiB available, under ${pmin}% and ${amin} GiB"
}
now_hm() { if [[ -n ${NOW_HM:-} ]]; then print -r -- "$NOW_HM"; else date -u +%H%M; fi; }
now_s() { if [[ -n ${NOW_S:-} ]]; then print -r -- "$NOW_S"; else date +%s; fi; }
# Why the clock holds a start: inside a no-start window, or no readable time (empty otherwise).
window_block_reason() {
  local hm w
  if (( $# )); then
    # UTC hours and minutes from the dispatch epoch, independent of the local zone.
    [[ $1 == <-> ]] || { print -r -- "clock unreadable"; return 0; }
    printf -v hm '%02d%02d' $(( $1 / 3600 % 24 )) $(( $1 / 60 % 60 )) || return 1
  else
    hm=$(now_hm) || hm=""
  fi
  [[ $hm == ([01][0-9]|2[0-3])[0-5][0-9] ]] ||
    { print -r -- "clock '$hm' unreadable"; return 0; }
  for w in 0025:0035 0425:0435 0825:0835 1625:1635; do
    (( 10#$hm >= 10#${w%:*} && 10#$hm <= 10#${w#*:} )) && { print -r -- "no-start window (${hm}Z)"; return 0; }
  done
  return 0
}
# Why free disk holds a start under <line> (empty when it doesn't).
disk_block_reason() {
  local f
  f=$(free_gb) && num "$f" "$1" || { print -r -- "free disk '$f' or line '$1' unreadable"; return 0; }
  at_least "$f" "$1" || print -r -- "free $f GB under line $1"
  return 0
}
# Prints the full-write line in GB, or "hold:<reason>".
full_write_line() {
  [ -r "$MARGIN_FILE" ] || { print -r -- "hold:margin file missing or unreadable"; return; }
  local m=$(head -1 "$MARGIN_FILE" | tr -d '[:space:]')
  [[ $m == <->(.<->|) ]] || { print -r -- "hold:margin '$m' is not a number"; return; }
  local now mt
  now=$(now_s) && mt=$(stat -f %m "$MARGIN_FILE" 2>/dev/null) && [[ $now == <-> && $mt == <-> ]] ||
    { print -r -- "hold:margin file's age unreadable"; return; }
  local age=$(( now - mt ))
  (( age <= 7200 )) || { print -r -- "hold:margin file is ${age}s old"; return; }
  awk -v m="$m" -v p="${PEAK_GB:-2.5}" -v a="${A2_RESERVE_GB:-0.35}" 'BEGIN{printf "%.2f", 63.0+m+p+a}'
}
# Runs checks in order and prints the first reason to hold. A check that returns non-zero holds too.
first_reason() {
  local c r
  for c in "$@"; do
    # An exit 0 in the subshell skips the marker. Only a normal return can clear.
    if (( ! ${+functions[$c]} )); then
      r="$c failed"
    elif r=$("$c" && print -r -- $'\ndone') && [[ $r == *$'\ndone' ]]; then
      r=${r%$'\ndone'}
      r=${r%$'\n'}
    else
      r=${r:-"$c failed"}
    fi
    [ -n "$r" ] && { print -r -- "$r"; return 0; }
  done
  return 0
}
file_block_reason() {
  [ -e "$WS" ] && { print -r -- "WRITE_STOP up"; return 0; }
  [ -n "${HOLD:-}" ] && [ -e "$HOLD" ] && print -r -- "hold file $HOLD present"
  return 0
}
full_write_disk_reason() {
  local line
  line=$(full_write_line)
  [[ $line == hold:* ]] && { print -r -- "${line#hold:}"; return 0; }
  disk_block_reason "$line"
}
config_disk_reason() { disk_block_reason "${START_AT_GB:-64.5}"; }
# A scheduled change needs a valid clock to determine which limit applies.
load_max() {
  local now
  if [[ -n ${LOAD_MAX_FROM_S:-} || -n ${LOAD_MAX_THEN:-} ]]; then
    if (( $# )); then now=$1; else now=$(now_s) || return 1; fi
    [[ $now == <-> && $LOAD_MAX_FROM_S == <-> ]] && num "$LOAD_MAX_THEN" || return 1
    if (( now >= LOAD_MAX_FROM_S )); then print -r -- "$LOAD_MAX_THEN"; return; fi
  fi
  print -r -- "${LOAD_MAX:-110}"
}
# Dispatch supplies the epoch and the load already measured. The waiting loop probes afresh.
load_block_reason() {
  local l max
  if (( $# )); then l=$2; else l=$(load1) || return 1; fi
  max=$(load_max "$@") || { print -r -- "clock or scheduled load limit unreadable"; return 0; }
  num "$l" || { print -r -- "load1 '$l' unreadable"; return 0; }
  under "$l" "$max" || print -r -- "load1 $l not under $max"
  return 0
}
# Why a full write may not start now (empty when it may). HOLD is an optional hold-file path.
full_write_block_reason() { first_reason file_block_reason window_block_reason full_write_disk_reason; }
# The configuration disk line is separate from the full-write margin above.
config_probe_reason() { first_reason file_block_reason config_disk_reason mem_block_reason; }
# run_grid.sh's waiting loop checks both resources and time restrictions on every pass.
config_block_reason() { first_reason config_probe_reason window_block_reason load_block_reason; }
