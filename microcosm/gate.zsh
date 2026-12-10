# Disk and timing gate shared by run_grid.sh and rerun_2157.sh (sourced, not run).
# Fleet ops' lines (~/reviews/fleet-ops/fleet-margin.md and their notes of 2026-12-01):
#   - WRITE_STOP: only its existence is read; never touch that name.
#   - No start inside 00:25-00:35, 04:25-04:35, 08:25-08:35 or 16:25-16:35Z.
#   - A grid configuration starts only while the one-minute load average is under
#     LOAD_MAX (110), the line local_start uses (Fleet ops, 2026-12-09).
#   - A full write starts only at free >= 63.0 + fleet-margin-gb + its own peak,
#     plus 0.35 kept for Fiscal Lab's A2. The margin file is read at every check;
#     a missing, unreadable, non-numeric or over-2-hour-old file holds the start.
# Overrides for tests only: FREE_GB_OVERRIDE, LOAD1_OVERRIDE, LOADAVG_RAW (what sysctl -n vm.loadavg
# prints, e.g. "{ 1.50 2.50 3.50 }"), LOADAVG_RC (that command's exit status, default 0),
# NOW_HM (HHMM UTC), NOW_S (epoch).
WS=${WS:-$HOME/reviews/fleet-ops/WRITE_STOP}
MARGIN_FILE=${MARGIN_FILE:-$HOME/reviews/fleet-ops/fleet-margin-gb}
# Free disk in GB (1e9 bytes), exact to the byte (nine decimals). df counts whole KiB, so this
# never reads above grid.py's own figure, and the gate never passes a configuration that grid.py
# would refuse at the same moment.
free_gb() {
  if [ -n "${FREE_GB_OVERRIDE:-}" ]; then print -r -- "$FREE_GB_OVERRIDE"
  else df -k ~ | tail -1 | awk '{printf "%.9f", $4*1024/1e9}'; fi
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
now_hm() { print -r -- "${NOW_HM:-$(date -u +%H%M)}"; }
now_s() { print -r -- "${NOW_S:-$(date +%s)}"; }
# True inside a no-start window.
in_window() {
  local hm=$(now_hm) w
  for w in 0025:0035 0425:0435 0825:0835 1625:1635; do
    (( 10#$hm >= 10#${w%:*} && 10#$hm <= 10#${w#*:} )) && return 0
  done
  return 1
}
# Prints the full-write line in GB, or "hold:<reason>".
full_write_line() {
  [ -r "$MARGIN_FILE" ] || { print -r -- "hold:margin file missing or unreadable"; return; }
  local m=$(head -1 "$MARGIN_FILE" | tr -d '[:space:]')
  [[ $m == <->(.<->|) ]] || { print -r -- "hold:margin '$m' is not a number"; return; }
  local age=$(( $(now_s) - $(stat -f %m "$MARGIN_FILE") ))
  (( age <= 7200 )) || { print -r -- "hold:margin file is ${age}s old"; return; }
  awk -v m="$m" -v p="${PEAK_GB:-2.5}" -v a="${A2_RESERVE_GB:-0.35}" 'BEGIN{printf "%.2f", 63.0+m+p+a}'
}
below() { awk -v f="$1" -v l="$2" 'BEGIN{exit !(f<l)}'; }
# Why a full write may not start now (empty when it may). HOLD is an optional hold-file path.
full_write_block_reason() {
  [ -e "$WS" ] && { print -r -- "WRITE_STOP up"; return; }
  [ -n "${HOLD:-}" ] && [ -e "$HOLD" ] && { print -r -- "hold file $HOLD present"; return; }
  in_window && { print -r -- "no-start window ($(now_hm)Z)"; return; }
  local line=$(full_write_line)
  [[ $line == hold:* ]] && { print -r -- "${line#hold:}"; return; }
  below "$(free_gb)" "$line" && { print -r -- "free $(free_gb) GB under line $line"; return; }
  return 0
}
# Why a grid configuration may not start now (empty when it may): run_grid.sh's per-configuration line.
config_block_reason() {
  [ -e "$WS" ] && { print -r -- "WRITE_STOP up"; return; }
  [ -n "${HOLD:-}" ] && [ -e "$HOLD" ] && { print -r -- "hold file $HOLD present"; return; }
  in_window && { print -r -- "no-start window ($(now_hm)Z)"; return; }
  below "$(free_gb)" "${START_AT_GB:-64.5}" && { print -r -- "free $(free_gb) GB under line ${START_AT_GB:-64.5}"; return; }
  local l=$(load1)
  [[ $l == <->(.<->|) ]] || { print -r -- "load1 '$l' unreadable"; return; }
  below "$l" "${LOAD_MAX:-110}" || { print -r -- "load1 $l not under ${LOAD_MAX:-110}"; return; }
  return 0
}
