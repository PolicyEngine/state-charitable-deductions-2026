#!/bin/zsh
# Rerun the whole grid at policyengine-us 2.157.1 (Max 2026-12-01: "Yes, start it").
# 2.154.1 predates 2.154.5, which drops the federal 0.5% floor from MA, WI and AR.
#
# Step 1 builds .venv-2157 (a full write; declared peak 2.5 GB for the env and the grid).
# It starts only when microcosm/gate.zsh's full_write_block_reason is empty:
#   - ~/reviews/fleet-ops/WRITE_STOP absent (only its existence is read; never touch it)
#   - no hold file microcosm/out/HOLD-2157 (Fleet ops' hold point; removed only on their GO)
#   - outside the 00:25-00:35, 04:25-04:35, 08:25-08:35 and 16:25-16:35Z windows
#   - free >= 63.0 + fleet-margin-gb (read at every check) + 2.5 + 0.35 kept for A2,
#     with a missing, non-numeric or over-2-hour-old margin file treated as a hold
# It checks every 5 minutes and gives up after 72 hours.
# Step 2 hands the configurations to run_grid.sh, which keeps its own per-configuration
# lines (64.5 start, WRITE_STOP, the no-start windows, the hold file, grid.py's own stop
# at 62.3, the size rule and the STOP file).
cd "${0:A:h}/.."
source microcosm/gate.zsh
export HOLD=microcosm/out/HOLD-2157
PEAK_GB=2.5
WAIT_UNTIL=$(( $(date +%s) + 259200 ))
log() { print -r -- "$(date -u +%FT%TZ) $*"; }

if [ ! -x .venv-2157/bin/python ]; then
  while reason=$(full_write_block_reason); [ -n "$reason" ]; do
    [ "$(date +%s)" -ge "$WAIT_UNTIL" ] && { log "gave up waiting to build .venv-2157 ($reason)"; exit 1; }
    log "waiting to build .venv-2157: $reason"
    sleep 300
  done
  log "START env build (free $(free_gb) GB, line $(full_write_line)); tell Fleet ops"
  uv venv --python 3.13 .venv-2157 && \
    uv pip install --python .venv-2157/bin/python \
      policyengine-us==2.157.1 h5py tables microdf-python huggingface-hub \
    || { log "env build FAILED"; exit 1; }
  log "END env build (free $(free_gb) GB; .venv-2157 $(du -sh .venv-2157 | cut -f1))"
fi

states=(AK AL AR AZ CA CO CT DC DE FL GA HI IA ID IL IN KS KY LA MA MD ME MI MN MO MS MT NC ND NE NH NJ NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY)
exec microcosm/run_grid.sh --py=.venv-2157/bin/python actual-2026-core actual-2026-decomp actual-2025 ${states/#/state-}
