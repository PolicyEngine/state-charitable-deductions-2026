# Batch cutoff, sourced by run_grid.sh and gate_then.zsh (not run). It stands apart from
# gate.zsh so a gate that fails to load still lets the cutoff end the batch.
# ask <check> [args...]: prints the check's reason to hold. A check that is missing or returns
# non-zero also prints a reason, so a broken check holds a start instead of clearing it.
ask() {
  (( ${+functions[$1]} )) || { print -r -- "$1 missing"; return 0; }
  local r
  r=$("$@") || r=${r:-"$1 failed"}
  print -r -- "$r"
}
# The current time in epoch seconds (NOW_S overrides it in tests). Discard failed reads.
epoch_now() {
  local n=${NOW_S:-}
  if [[ -z $n ]]; then n=$(date +%s 2>/dev/null) || return 1; fi
  [[ $n == <-> ]] && print -r -- "$n"
}
# cutoff_reason <out folder>: <out folder>/NO_START_AFTER holds one UTC time written as
# YYYY-MM-DDTHH:MM:SSZ (Fleet ops, 2026-12-15). From that second no configuration starts: this
# touches <out folder>/STOP, so run_grid.sh ends the batch rather than waiting, and a later launch
# resumes it once STOP and the cutoff are cleared. A file that holds anything else, a date that
# doesn't exist, or an unreadable clock holds the start without STOP.
cutoff_reason() {
  local f=$1/NO_START_AFTER t s n roundtrip
  [ -e "$f" ] || [ -L "$f" ] || return 0
  t=$(cat "$f" 2>/dev/null)
  if [[ $t == [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z ]]; then
    # macOS date turns February 30 into March 2, so the parsed time must print back unchanged.
    s=$(date -j -u -f '%Y-%m-%dT%H:%M:%SZ' "$t" +%s 2>/dev/null) && [[ $s == <-> ]] &&
      roundtrip=$(date -u -r "$s" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null) && [[ $roundtrip == "$t" ]] || s=""
  fi
  [ -n "$s" ] || { print -r -- "NO_START_AFTER '$t' unreadable"; return 0; }
  n=$(epoch_now) && [[ $n == <-> ]] || { print -r -- "clock unreadable, so the cutoff $t can't be checked"; return 0; }
  (( n < s )) && return 0
  : > "$1/STOP"
  print -r -- "no configuration starts from $t (touched STOP)"
}
