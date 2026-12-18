# Mirror grid.scenarios(config) without loading the model in the waiting process.
# A reform changes the tag before the producer appends the bump suffix.
set_expected_scenarios() {
  local suffix
  local -a suffixes=("")
  if [[ $1 == actual-2026-decomp ]]; then
    suffixes=(_no_170p _no_floor _no_68 _no_all)
  fi
  expected=()
  for suffix in "${suffixes[@]}"; do
    expected+=("observed$suffix" "observed${suffix}_bump"
               "zero$suffix" "zero${suffix}_bump" "zero_share$suffix")
  done
}
