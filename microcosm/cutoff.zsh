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
# Parse NO_START_AFTER before sampling the clock. Set cutoff_utc and cutoff_s in the
# caller, leaving both empty when there is no cutoff. Invalid files hold without STOP.
read_cutoff() {
  local f=$1/NO_START_AFTER roundtrip
  cutoff_utc="" cutoff_s=""
  [ -e "$f" ] || [ -L "$f" ] || return 0
  cutoff_utc=$(cat "$f" 2>/dev/null) || return 1
  [[ $cutoff_utc == [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z ]] || return 1
  # macOS date normalizes February 30, so require the original UTC spelling back.
  cutoff_s=$(date -j -u -f '%Y-%m-%dT%H:%M:%SZ' "$cutoff_utc" +%s 2>/dev/null) &&
    [[ $cutoff_s == <-> ]] &&
    roundtrip=$(date -u -r "$cutoff_s" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null) &&
    [[ $roundtrip == "$cutoff_utc" ]]
}
# At the cutoff, touch STOP so the runner ends the batch even if another check also holds.
cutoff_at() {
  local out=$1 now=$2 seconds=$3 utc=$4
  [[ -n $seconds ]] || return 0
  (( now < seconds )) && return 0
  if : > "$out/STOP"; then
    print -r -- "no configuration starts from $utc (touched STOP)"
  else
    print -r -- "no configuration starts from $utc (could not touch STOP)"
  fi
}
# The waiting loop needs a fresh cutoff and time on every check.
cutoff_reason() {
  local cutoff_utc cutoff_s n
  read_cutoff "$1" || { print -r -- "NO_START_AFTER '$cutoff_utc' unreadable"; return 0; }
  [[ -n $cutoff_s ]] || return 0
  n=$(epoch_now) && [[ $n == <-> ]] || { print -r -- "clock unreadable, so the cutoff $cutoff_utc can't be checked"; return 0; }
  cutoff_at "$1" "$n" "$cutoff_s" "$cutoff_utc"
}
