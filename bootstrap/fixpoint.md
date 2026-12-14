# Bootstrap fixpoint evidence

Recorded 2026-12-14 on linux/x64 by `bootstrap/bootstrap.sh` after the
C-free machine-code bootstrap cutover (stage 0 = checked-in self-hosted seed):

```text
stage 0 seed:   bootstrap/build/ceru-self (checked-in self-hosted compiler)
stage 1:        stage 0 builds bootstrap/src/main.ceru with --backend machine
stage 2:        stage 1 builds the same sources with --backend machine
stage 3:        stage 2 builds the same sources with --backend machine
modules:        23
functions:      1329
stage1 ELF:     4,521,032 bytes
stage2 ELF:     4,521,032 bytes
stage3 ELF:     4,521,032 bytes
sha256:         2646e7e2f8e82629f6f8f30e04b5557080ca8fe83503a0664f5589abdb694b78
binary cmp:     stage1 == stage2 == stage3
```

`cmp build/bootstrap/stage1 build/bootstrap/stage2` and
`cmp build/bootstrap/stage2 build/bootstrap/stage3` compare equal. No C source
is emitted (`stage*.c` absent); each stage is a static x86-64 Linux ELF with no
dynamic section or undefined symbols, produced without `cc`/`as`/`ld`. The
feature fixture output matches, and every `bootstrap/tests/err_*.ceru` fixture
fails with a catalogued code.

Reproduce:

```bash
bootstrap/bootstrap.sh
sha256sum build/bootstrap/stage1 build/bootstrap/stage2 build/bootstrap/stage3
```
