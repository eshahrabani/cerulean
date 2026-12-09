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

# The installed seed is always the previous compiler generation.  It may or
# may not understand --link-c; probe once so stage 1 builds with the seed's
# supported behavior (the compiler itself needs host services).
STAGE1_FLAGS=""
if "$OUT/ceru-self0" build bootstrap/tests/ok_hello.ceru --backend c --link-c --out "$OUT/link-probe" >/dev/null 2>&1; then
    STAGE1_FLAGS="--link-c"
fi

echo "[bootstrap] stage 1 (seed builds the compiler)"
"$OUT/ceru-self0" build bootstrap/src/main.ceru --backend c $STAGE1_FLAGS --out "$OUT/stage1"

echo "[bootstrap] stage 1 self-check"
"$OUT/stage1" check bootstrap/src/main.ceru

echo "[bootstrap] stage 2 (stage 1 builds itself)"
"$OUT/stage1" build bootstrap/src/main.ceru --backend c --link-c --out "$OUT/stage2"

echo "[bootstrap] stage 2 self-check"
"$OUT/stage2" check bootstrap/src/main.ceru

echo "[bootstrap] stage 3 (stage 2 rebuilds; fixpoint)"
"$OUT/stage2" build bootstrap/src/main.ceru --backend c --link-c --out "$OUT/stage3"

echo "[bootstrap] fixpoint: stage2.c == stage3.c"
cmp "$OUT/stage2.c" "$OUT/stage3.c"

echo "[bootstrap] fixpoint: stage2 binary == stage3 binary"
if command -v strip >/dev/null 2>&1; then
    strip -s "$OUT/stage2" "$OUT/stage3"
fi
cmp "$OUT/stage2" "$OUT/stage3"

echo "[bootstrap] stage 3 compiles and runs the feature fixture (freestanding)"
"$OUT/stage3" build bootstrap/tests/ok_features.ceru --backend c --out "$OUT/ok_features"
ACTUAL=$("$OUT/ok_features")
EXPECTED=$'3,4;1,2; total=10 area=15 a=1\npositive'
if [ "$ACTUAL" != "$EXPECTED" ]; then
    echo "unexpected output:" >&2
    printf '%s\n' "$ACTUAL" >&2
    exit 1
fi

echo "[bootstrap] negative checker fixtures"
for f in bootstrap/tests/err_*.ceru; do
    if "$OUT/stage3" check "$f" >"$OUT/negative.log" 2>&1; then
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
cp "$OUT/stage3" bootstrap/build/ceru-self
cp "$OUT/stage3" build/selfhost/ceru-self

echo "[bootstrap] ok"
echo "[bootstrap] installed bootstrap/build/ceru-self"
