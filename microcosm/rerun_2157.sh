#!/bin/zsh
# Rerun the whole grid at policyengine-us 2.157.1 (Max 2026-12-01: "Yes, start it").
# 2.154.1 predates 2.154.5, which drops the federal 0.5% floor from MA, WI and AR.
#
# Step 1 builds .venv-2157 (a full write: measured .venv 570 MB plus a uv cache
# allowance). It starts only when all of Fleet ops' full-write lines hold
# (~/reviews/fleet-ops/fleet-margin.md, read 2026-12-01 21:5xZ):
#   - ~/reviews/fleet-ops/WRITE_STOP absent (only its existence is read; never touch it)
#   - free >= START_GB (69.4 = 63.0 + margin 3.82 + this job's declared 2.5 GB peak)
#   - outside the 00:25-00:35, 04:25-04:35, 08:25-08:35 and 16:25-16:35Z windows
#   - no microcosm/out/HOLD-2157 file (the hold point: touch it to keep this waiting)
# It checks every 5 minutes and gives up after 72 hours.
# Step 2 hands the configurations to run_grid.sh, which keeps its own per-configuration
# disk lines, heavy-run lock and size rule.
cd "${0:A:h}/.."
START_GB=${START_GB:-69.4}
WAIT_UNTIL=$(( $(date +%s) + 259200 ))
WS=$HOME/reviews/fleet-ops/WRITE_STOP
HOLD=microcosm/out/HOLD-2157
free_gb() { df -k ~ | tail -1 | awk '{printf "%.2f", $4*1024/1e9}'; }
in_window() {
  local hm=$(date -u +%H%M)
  for w in 0025:0035 0425:0435 0825:0835 1625:1635; do
    [ "$hm" -ge "${w%:*}" ] && [ "$hm" -le "${w#*:}" ] && return 0
  done
  return 1
}
blocked() { [ -e "$WS" ] || [ -e "$HOLD" ] || in_window || awk -v f="$(free_gb)" -v l="$START_GB" 'BEGIN{exit !(f<l)}'; }
log() { print -r -- "$(date -u +%FT%TZ) $*"; }

if [ ! -x .venv-2157/bin/python ]; then
  while blocked; do
    [ "$(date +%s)" -ge "$WAIT_UNTIL" ] && { log "gave up waiting to build .venv-2157 (free $(free_gb))"; exit 1; }
    log "waiting to build .venv-2157: free $(free_gb) GB (line $START_GB), WRITE_STOP $([ -e "$WS" ] && echo up || echo absent), hold $([ -e "$HOLD" ] && echo up || echo absent)"
    sleep 300
  done
  log "START env build (free $(free_gb) GB); tell Fleet ops"
  uv venv --python 3.13 .venv-2157 && \
    uv pip install --python .venv-2157/bin/python \
      policyengine-us==2.157.1 h5py tables microdf-python huggingface-hub \
    || { log "env build FAILED"; exit 1; }
  log "END env build (free $(free_gb) GB; .venv-2157 $(du -sh .venv-2157 | cut -f1))"
fi

states=(AK AL AR AZ CA CO CT DC DE FL GA HI IA ID IL IN KS KY LA MA MD ME MI MN MO MS MT NC ND NE NH NJ NM NV NY OH OK OR PA RI SC SD TN TX UT VA VT WA WI WV WY)
exec microcosm/run_grid.sh --py=.venv-2157/bin/python actual-2026-core actual-2026-decomp actual-2025 ${states/#/state-}
