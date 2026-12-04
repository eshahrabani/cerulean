#!/usr/bin/env bash
# Autoresearch benchmark: self-hosted Cerulean LLVM compiler versus C, C++,
# and Rust on the 19-workload comparative suite.  Rebuilds the compiler from
# the current sources, then measures fresh baselines and Cerulean in the same
# process-pinned rounds.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd -P)"
OUT="$ROOT/build/autoresearch"
CERU="$OUT/ceru-self"
mkdir -p "$OUT"

echo "[autoresearch] building self-hosted compiler from bootstrap/src (reference C backend)"
CERULEAN_REFERENCE=1 ./ceru build bootstrap/src/main.ceru --backend c --out "$CERU"
if [ ! -x "$CERU" ]; then
    echo "[autoresearch] compiler build produced no executable" >&2
    exit 1
fi
"$CERU" --version >/dev/null

echo "[autoresearch] benchmarking Cerulean LLVM versus C, C++, Rust"
CERULEAN_SELF="$CERU" python3 benchmark/comparative/run_comparative_benchmarks.py \
    --languages c,cpp,rust \
    --repetitions 3 \
    --warmups 1 \
    --build-repetitions 1 \
    --output "$OUT/report.json" \
    --markdown "$OUT/report.md"

python3 benchmark/autoresearch_metrics.py "$OUT/report.json"
