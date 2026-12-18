# Bootstrap fixpoint evidence

Canonical measurements from the self-hosted compiler's machine-backend
bootstrap (stage 0 = checked-in self-hosted seed, built on linux/x64):

```text
stage 0 seed:   bootstrap/build/ceru-self (checked-in self-hosted compiler)
stage 1:        stage 0 builds bootstrap/src/main.ceru with --backend machine
stage 2:        stage 1 builds the same sources with --backend machine
stage 3:        stage 2 builds the same sources with --backend machine
modules:        26
functions:      1934
stage1 ELF:     4,779,368 bytes
stage2 ELF:     4,779,368 bytes
stage3 ELF:     4,779,368 bytes
sha256:         106a6745c3590e4b91248cb53f2c159d357aacdc2308ac0f5634cbf4f7651815
binary cmp:     stage1 == stage2 == stage3
```

The checked-in stage1/stage2/stage3 ELFs compare equal. `bootstrap/bootstrap.sh`
itself asserts `stage2 == stage3` (it does not check stage1) and rejects only
`stage2.c`/`stage3.c`; the script contains no SHA-256 assertion. Each stage is
a static x86-64 Linux ELF with no dynamic section or undefined symbols,
produced without `cc`/`as`/`ld`. The feature fixture output matches, and every
`bootstrap/tests/err_*.ceru` fixture fails with a catalogued code.

Reproduce:

```bash
bootstrap/bootstrap.sh
sha256sum build/bootstrap/stage1 build/bootstrap/stage2 build/bootstrap/stage3
```
