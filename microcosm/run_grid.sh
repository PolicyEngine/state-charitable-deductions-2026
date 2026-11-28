#!/bin/zsh
# Run grid configurations one at a time, each under the machine's heavy-run lock,
# so other sessions' heavy jobs can take the lock between configurations.
# usage: microcosm/run_grid.sh <config>...   (finished scenarios are skipped)
cd "${0:A:h}/.."
for c in "$@"; do
  print -r -- "$(date -u +%FT%TZ) start $c"
  HEAVY_CAP_MB=24576 ~/reviews/us-hub/scripts/heavy_run.sh "giving-$c" .venv-bundle/bin/python -I microcosm/grid.py "$c" \
    2>>microcosm/out/grid.err
  print -r -- "$(date -u +%FT%TZ) end $c exit $?"
done
