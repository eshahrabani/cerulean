# Bootstrap fixpoint evidence

Canonical measurements from the self-hosted compiler's machine-backend
bootstrap (stage 0 = checked-in self-hosted seed, built on linux/x64):

```text
stage 0 seed:   bootstrap/build/ceru-self (checked-in self-hosted compiler)
stage 1:        stage 0 builds bootstrap/src/main.ceru with --backend machine
stage 2:        stage 1 builds the same sources with --backend machine
stage 3:        stage 2 builds the same sources with --backend machine
modules:        26
functions:      1935
stage1 ELF:     4,788,056 bytes
stage2 ELF:     4,788,056 bytes
stage3 ELF:     4,788,056 bytes
sha256:         8024f4aa88d5b2d9413d6397cbaac68b0258ef1e6b4ae47c381b91a9ed437b5f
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
