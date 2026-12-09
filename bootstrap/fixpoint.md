# Bootstrap fixpoint evidence

Recorded 2026-12-08 on linux/x64 by `bootstrap/bootstrap.sh` after the
self-hosted cutover (stage 0 = installed self-hosted binary):

```text
stage 0 seed:   installed self-hosted compiler (legacy fallback)
stage 1:        self-hosted compiler builds bootstrap/src/main.ceru
stage 2:        stage 1 builds the same sources
modules:        20
functions:      1065
stage1.c:       4,190,442 bytes
stage2.c:       4,190,442 bytes
sha256:         04cb8cbaa75ea7a1e4a6ca2048b0678abb602f2ce7328c3de3715450d2fdfd64
binary sha256:  6def4030ed0346f05c3a225e30fd6c98ac60352d1824dfe56bb430bfa1aa11e0
binary cmp:     stage1 == stage2
```

`cmp build/bootstrap/stage1.c build/bootstrap/stage2.c` and the stripped
stage-1/stage-2 binaries compare equal; the feature
fixture output matches, and every `bootstrap/tests/err_*.ceru` fixture fails
with a catalogued code.

Reproduce:

```bash
bootstrap/bootstrap.sh
sha256sum build/bootstrap/stage1.c build/bootstrap/stage2.c
```
