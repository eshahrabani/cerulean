# Diagnostic catalog

This catalog is normative for the listed codes. Codes are stable: a code may be deprecated but never reused with a different meaning. New codes may be added in the appropriate range.

## Code ranges

| Range | Area |
|---|---|
| `E0xxx` | Lexing and parsing |
| `E1xxx` | Names, modules, imports, visibility |
| `E2xxx` | Types, generics, inference, casts |
| `E3xxx` | Ownership, moves, borrows, drops |
| `E4xxx` | Contracts and static resource analyses |
| `E5xxx` | Capabilities, authority, policy |
| `E6xxx` | FFI, unsafe, ABI, assembly |
| `E7xxx` | Concurrency and async |
| `E8xxx` | Build, packaging, reproducibility |
| `E9xxx` | Agent trust protocol and verification integrity |
| `F0xxx` | Foreign toolchain diagnostics |
| `W0xxx` | Warnings and lints |
| `R0xxx` | Runtime/test violations |

## Severity policy

- Errors fail `ceru check` and `ceru verify`.
- Warnings are reported. The default `ceru verify` policy promotes correctness warnings `W0102`, `W0103`, and `W0301` to errors. Deprecation and authority warnings are reported but do not fail unless policy denies them.
- `@allow(W####, "reason")` suppresses a warning with an audited reason. Blanket suppression and suppressing errors are not permitted.
- Notes are informational and never fail a check.

## Lexing and parsing

| Code | Meaning | Fixable |
|---|---|---|
| `E0001` | Unexpected token or end of file | No |
| `E0002` | Missing semicolon | Yes |
| `E0003` | Mismatched or missing delimiter | Yes |
| `E0004` | Invalid literal or escape | No |
| `E0005` | Missing or mismatched `end LANG` foreign block terminator | Yes |
| `E0006` | Invalid UTF-8 or non-ASCII identifier | No |
| `E0007` | Reserved keyword used as an identifier | Yes |

## Names, modules, imports, visibility

| Code | Meaning | Fixable |
|---|---|---|
| `E0101` | Unknown module | Yes |
| `E0102` | Unknown symbol | No |
| `E0103` | Duplicate import | Yes |
| `E0104` | Import/module cycle | No |
| `E0105` | Shadowing a local, parameter, or item | Yes |
| `E0106` | Module declaration does not match file path | Yes |
| `E0107` | Unused import | Yes |
| `E0108` | Duplicate definition | No |
| `E0109` | Orphan implementation | No |
| `E0110` | Incoherent or overlapping implementation | No |
| `E0111` | Private item accessed from another module | No |
| `E0112` | Unused local or parameter | Yes |
| `E0113` | Naming convention violation | Yes |
| `E0114` | `self` used outside a method | No |
| `E0115` | Unreachable code | Yes |
| `E0116` | Dead item or unused declaration | Yes |

## Types, generics, inference, casts

| Code | Meaning | Fixable |
|---|---|---|
| `E0201` | Type mismatch | Yes |
| `E0202` | Unknown type | No |
| `E0203` | Missing or unknown field | Yes |
| `E0204` | Non-exhaustive match | Yes |
| `E0205` | Ambiguous local inference | Yes |
| `E0206` | Invalid cast | Yes |
| `E0207` | Unsatisfied generic bound | No |
| `E0208` | Wrong number of arguments or type arguments | No |
| `E0209` | Missing return on a path | Yes |
| `E0210` | Invalid optional chain | No |
| `E0211` | Invalid type pattern | No |
| `E0212` | Interface is not object-safe | No |
| `E0213` | Recursive generic instantiation does not terminate | No |
| `E0214` | Tuple/array arity mismatch | Yes |
| `E0215` | `Never` used as a value | No |
| `E0216` | Nested or repeated optional-type suffix (`T??`) | Yes |
| `E0217` | Invalid numeric or floating-point conversion | Yes |

## Ownership, moves, borrows, drops

| Code | Meaning | Fixable |
|---|---|---|
| `E0301` | Use after move | Yes |
| `E0302` | Use of uninitialized local | Yes |
| `E0303` | Move out of a borrowed place | Yes |
| `E0304` | Cannot return a view/borrow | Yes |
| `E0305` | Mutation while a shared borrow is live | Yes |
| `E0306` | Conflicting exclusive borrow | Yes |
| `E0307` | `take` requires an owned place | Yes |
| `E0308` | `inout` requires a mutable place | Yes |
| `E0309` | View escapes its extent | Yes |
| `E0310` | View stored in a field/collection/returned | Yes |
| `E0311` | Use after drop or double drop | Yes |
| `E0312` | Missing initialization before use | Yes |
| `E0313` | Move out of an indexed collection | Yes |
| `E0314` | Borrow of a temporary | Yes |

## Contracts and resource analyses

| Code | Meaning | Fixable |
|---|---|---|
| `E0401` | Contract expression has non-`bool` type | No |
| `E0402` | Contract expression is not `@pure` | No |
| `E0403` | Contract expression may allocate or panic | No |
| `E0404` | `@unchecked` missing a reason | Yes |
| `E0405` | Invariant is not a boolean expression | No |
| `E0406` | `@no_alloc` violation | No |
| `E0407` | `@no_panic` violation | No |
| `E0408` | `@pure` violation | No |
| `E0409` | `assume` outside a property test | Yes |
| `E0410` | `old(...)` outside an `ensures` clause | Yes |
| `E0411` | `result` outside an `ensures` clause | Yes |
| `E0412` | Test/property declaration in an invalid position | No |

## Capabilities and policy

| Code | Meaning | Fixable |
|---|---|---|
| `E0501` | Missing capability | Yes |
| `E0502` | Capability denied by policy | No |
| `E0503` | Attenuation attempts to widen authority | No |
| `E0504` | Broad authority not allowed by policy | No |
| `E0505` | Capability used in a `@pure` function | No |
| `E0506` | Capability value escapes its allowed scope | No |
| `E0507` | Real capability constructed outside the runtime | No |
| `E0508` | Varying capability type in a generic/dynamic context | No |

## FFI, unsafe, ABI, assembly

| Code | Meaning | Fixable |
|---|---|---|
| `E0601` | Unsafe operation outside an `unsafe` block | Yes |
| `E0602` | Missing or empty `unsafe` reason | Yes |
| `E0603` | Invalid `@repr("C")` type or layout | No |
| `E0604` | ABI mismatch between declaration and foreign symbol | No |
| `E0605` | Unwinding across the FFI boundary | No |
| `E0606` | Inline asm target mismatch or missing `@cfg` | Yes |
| `E0607` | Invalid inline asm operand, constraint, or option | No |
| `E0608` | Foreign declaration signature mismatch | No |
| `E0609` | Unsupported foreign construct | No |
| `E0610` | Raw pointer dereference in safe code | Yes |
| `E0611` | Foreign call in safe code | Yes |
| `E0612` | Inline asm in safe code | Yes |
| `E0613` | Intrinsic is undeclared, misplaced, or unavailable on the selected target | No |

## Concurrency and async

| Code | Meaning | Fixable |
|---|---|---|
| `E0701` | Captured value is not `Send` | No |
| `E0702` | Shared capture is not `Sync` | No |
| `E0703` | Borrow lives across `await` | Yes |
| `E0704` | Detached task in safe code | Yes |
| `E0705` | Task or borrow escapes its structured scope | No |
| `E0706` | Blocking operation in an async context | Yes |
| `E0707` | Task join result ignored without handling | Yes |

## Build, packaging, reproducibility

| Code | Meaning | Fixable |
|---|---|---|
| `E0801` | Build is not reproducible | No |
| `E0802` | Dependency hash mismatch | No |
| `E0803` | Required foreign toolchain or target missing | No |
| `E0804` | Package dependency cycle | No |
| `E0805` | Undeclared feature | Yes |
| `E0806` | Invalid manifest or build/foreign metadata (including path-like link or soname) | No |
| `E0807` | Foreign source/header changed without cache invalidation | Yes |
| `E0808` | Policy/feature mismatch across target | No |
| `E0809` | Construct is not supported by the selected backend | No |
| `E0810` | Foreign module requires an incompatible or unavailable runtime/ABI profile | No |

## Agent trust protocol and verification integrity

Codes `E0901`–`E0906` are canonically defined in this catalog and report a
rejected proof-carrying operation from [`../18-agent-trust.md`](../18-agent-trust.md)
(§18.6 links here). They are not fixable: a fix would have to author the
change, the declaration, or the base hashes, which is the caller's decision,
not a mechanical edit.

| Code | Meaning | Fixable |
|---|---|---|
| `E0901` | Patch base is stale or missing a required symbol hash | No |
| `E0902` | Patch changes authority or trust without a matching declaration | No |
| `E0903` | Patch changes contracts, public API, or tests without a matching declaration; or declares a change that did not occur | No |
| `E0904` | Patch edit is malformed, overlapping, out of range, non-canonical, or cannot be applied | No |
| `E0905` | Semantic slice is incomplete or cannot be materialized | No |
| `E0906` | Attestation does not match the current tree | No |

## Foreign toolchain diagnostics

| Code | Meaning | Fixable |
|---|---|---|
| `F0001` | C compiler error in a foreign block/module | No |
| `F0002` | C++ compiler error in a foreign block/module | No |
| `F0003` | Rust compiler error in a foreign block/module | No |
| `F0004` | Assembler error | No |
| `F0005` | Foreign ABI layout mismatch | No |
| `F0006` | Unsupported header/macro construct | No |

Foreign diagnostics always include the foreign source span and the Cerulean declaration span. The original toolchain message is preserved.

## Warnings

| Code | Meaning | Fixable |
|---|---|---|
| `W0101` | Use of a deprecated item | Yes |
| `W0102` | Ignored `@must_use` result | Yes |
| `W0103` | Panicking `unwrap`/`expect` in library code | Yes |
| `W0201` | Broad authority (`Caps` or multiple capabilities) | No |
| `W0202` | Unused capability parameter | Yes |
| `W0203` | Unnecessary `unsafe` block | Yes |
| `W0301` | Contract is neither runtime-checked nor statically proven | No |
| `W0302` | Large amount of generated/foreign code in one file | No |

## Runtime and test violations

| Code | Meaning |
|---|---|
| `R0001` | Contract violation |
| `R0002` | Explicit panic |
| `R0003` | Arithmetic overflow |
| `R0004` | Index out of bounds |
| `R0005` | Allocation failure |
| `R0006` | Task panic |
| `R0007` | FFI abort or unwinding conversion |
| `R0008` | Assertion failure |
| `R0009` | Timeout or cancellation |
| `R0010` | Test property counterexample |

Runtime codes appear in test results and runtime reports, not in `ceru check` diagnostics unless a static analysis can prove them. They are stable but may have platform-specific messages.

## Fix rules

A fix is a set of non-overlapping edits. Each fix has:

- a human-readable title;
- a confidence in `[0,1]`;
- `semantics_preserving: true|false`;
- one or more edits with byte spans and replacements.

Rules:

- `ceru fix --safe` applies only fixes with `confidence >= 0.9` and `semantics_preserving == true`.
- `ceru fix --all` applies all fixes, including behavior-changing ones, after reporting them.
- A fix must be deterministic. The same diagnostic on the same input produces the same edit.
- A fix may be empty only if the diagnostic is not fixable; fixable diagnostics must have at least one edit.
- Overlapping edits are rejected; the compiler chooses the root-cause fix.
- Fixes never introduce `unsafe` unless the diagnostic explicitly requires it and the fix is marked behavior-changing.

## Adding codes

1. Choose the correct range.
2. Add the code to this catalog with meaning and fixability; severity follows the range policy above.
3. Add a fixture under `fixtures/` that validates against the schema.
4. Add a conformance test.
5. Do not change the meaning of an existing code. Deprecate and add a new one.
