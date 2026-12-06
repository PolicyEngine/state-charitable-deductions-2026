#!/bin/zsh
# Body of a grid launchd job: run the configurations, then leave launchd.
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 NUMEXPR_NUM_THREADS=4 OMP_WAIT_POLICY=PASSIVE
label=$1; shift
cd "${0:A:h}/.."
microcosm/run_grid.sh "$@"
print -r -- "$(date -u +%FT%TZ) batch done; leaving launchd"
plist="$HOME/Library/LaunchAgents/$label.plist"
[ -f "$plist" ] && mv "$plist" "$plist.done"
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null
