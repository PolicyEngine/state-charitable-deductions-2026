#!/bin/zsh
# Rerun the household sweep at the three model versions in play (one-shot).
cd "${0:A:h}/.."
for pair in "2.2.2 .venv-bundle/bin/python" "2.154.1 .venv/bin/python" "2.49.2 $HOME/PolicyEngine/givecalc/.venv/bin/python"; do
  v=${pair%% *}; py=${pair#* }
  print -r -- "$(date -u +%FT%TZ) sweep $v start"
  OMP_NUM_THREADS=1 $py -I scripts/sweep.py results/sweep-$v.csv.tmp && mv results/sweep-$v.csv.tmp results/sweep-$v.csv \
    && $py -I scripts/analyze.py results/sweep-$v.csv results/states-$v.csv
  print -r -- "$(date -u +%FT%TZ) sweep $v exit $?"
done
print -r -- "$(date -u +%FT%TZ) sweeps done"
