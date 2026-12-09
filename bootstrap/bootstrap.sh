#!/usr/bin/env bash
# Reproducible bootstrap check: stage 0 -> stage 1 -> stage 2 -> fixpoint.
# Stage 0 is the only step allowed to use the Python reference; when Python is
# unavailable the previously installed self-hosted binary is used as the seed.
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=build/bootstrap
mkdir -p "$OUT"

if [ -x build/selfhost/ceru-self ]; then
    echo "[bootstrap] stage 0 (installed self-hosted seed)"
    cp build/selfhost/ceru-self "$OUT/ceru-self0"
elif [ -x bootstrap/build/ceru-self ]; then
    echo "[bootstrap] stage 0 (checked-in self-hosted seed)"
    cp bootstrap/build/ceru-self "$OUT/ceru-self0"
elif command -v python3 >/dev/null 2>&1 && python3 -c 'import sys' >/dev/null 2>&1; then
    echo "[bootstrap] stage 0 (legacy first-generation compiler)"
    python3 legacy/ceru build bootstrap/src/main.ceru --backend c --out "$OUT/ceru-self0"
else
    echo "[bootstrap] no stage-0 seed: no self-hosted binary and python3 unavailable" >&2
    exit 1
fi

echo "[bootstrap] stage 0 self-check"
"$OUT/ceru-self0" check bootstrap/src/main.ceru

echo "[bootstrap] stage 1 (self-built)"
"$OUT/ceru-self0" build bootstrap/src/main.ceru --backend c --out "$OUT/stage1"

echo "[bootstrap] stage 1 self-check"
"$OUT/stage1" check bootstrap/src/main.ceru

echo "[bootstrap] stage 2 (stage 1 builds itself)"
"$OUT/stage1" build bootstrap/src/main.ceru --backend c --out "$OUT/stage2"

echo "[bootstrap] fixpoint: stage1.c == stage2.c"
cmp "$OUT/stage1.c" "$OUT/stage2.c"

echo "[bootstrap] fixpoint: stage1 binary == stage2 binary"
if command -v strip >/dev/null 2>&1; then
    strip -s "$OUT/stage1" "$OUT/stage2"
fi
cmp "$OUT/stage1" "$OUT/stage2"

echo "[bootstrap] stage 2 compiles and runs the feature fixture"
"$OUT/stage2" build bootstrap/tests/ok_features.ceru --backend c --out "$OUT/ok_features"
ACTUAL=$("$OUT/ok_features")
EXPECTED=$'3,4;1,2; total=10 area=15 a=1\npositive'
if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "unexpected output:" >&2
    printf '%s\n' "$ACTUAL" >&2
    exit 1
fi

echo "[bootstrap] negative checker fixtures"
for f in bootstrap/tests/err_*.ceru; do
    if "$OUT/stage2" check "$f" >"$OUT/negative.log" 2>&1; then
        echo "expected failure: $f" >&2
        exit 1
    fi
    if ! grep -q 'E0' "$OUT/negative.log"; then
        echo "missing diagnostic code for $f" >&2
        cat "$OUT/negative.log" >&2
        exit 1
    fi
done

mkdir -p bootstrap/build build/selfhost
cp "$OUT/stage2" bootstrap/build/ceru-self
cp "$OUT/stage2" build/selfhost/ceru-self

echo "[bootstrap] ok"
echo "[bootstrap] installed bootstrap/build/ceru-self"
