# 04 — Lexical and syntax

## 4.1 Source encoding and identifiers

- Source is UTF-8.
- Identifiers are ASCII-only: `[A-Za-z_][A-Za-z0-9_]*`.
- Identifiers are case-sensitive.
- Unicode is allowed in string contents and comments, not in identifiers. This prevents homoglyph confusion and tokenizer fragmentation.
- Naming conventions are enforced by the formatter/linter:
  - modules and files: `lower_snake_case`;
  - values, functions, parameters: `lower_snake_case`;
  - types, interfaces, enum variants: `UpperCamelCase`;
  - constants and statics: `SCREAMING_SNAKE_CASE`.

## 4.2 Comments

- `//` line comment.
- `/* ... */` block comment, non-nesting, like C.
- `///` doc comment attached to the following item.
- Comments are preserved by the formatter and attached to syntax nodes. The formatter never drops a comment silently.

## 4.3 Keywords and reserved names

Global keywords:

```
as asm async await break const continue dyn else enum extern false fn for foreign
if impl import in inout interface is let loop match module move pub
requires ensures invariant return self static struct take test property forall
true try type unsafe unknown var while
```

Reserved type names:

```
bool char i8 i16 i32 i64 u8 u16 u32 u64 isize usize f32 f64
Text Bytes Option Result List Map Set Never
```

Contextual keywords, recognized only in their grammar position:

```
include link code end C C++ Rust Asm
old result implies
mut
```

Prelude identifiers, not keywords:

```
Some None Ok Err print eprint assert assume panic
```

Primitive type names and prelude names are reserved and cannot be shadowed.

## 4.4 Literals

| Literal | Syntax |
|---|---|
| Boolean | `true`, `false` |
| Integer | `123`, `1_000`, `0xFF`, `0b1010`, `0o755`, suffixes `i8`–`i64`, `u8`–`u64`, `isize`, `usize` |
| Float | `1.0`, `1e9`, suffixes `f32`, `f64` |
| Character | `'a'`, `'\n'`, `'\u{1F600}'` |
| String | `"..."` with `\n`, `\t`, `\r`, `\\`, `\"`, `\0`, `\u{...}` |
| Bytes | `b"..."` with ASCII characters and `\xNN` escapes |
| Raw string | `r"..."`, no escapes, may span lines, may not contain `"` |
| Interpolated string | `f"..."` with `{}` holes and `{{`/`}}` escapes |

- Integer literals default to `i32`; float literals default to `f64`.
- A literal is checked against its expected type. If the value does not fit, that is a compile error.
- There are no implicit numeric conversions. `1u8 + 1u32` is a type error.
- Ordinary `"..."` and interpolated `f"..."` strings are single-line. A newline in one is `E0004`. Use explicit joins, a multiline raw string, or a foreign `code` block.
- A raw string `r"..."` may span multiple lines. Its content is the exact UTF-8 text between the opening `r"` and the first following `"`, which terminates it. There are no escapes; `"` cannot appear in the content. Line endings inside the literal are normalized: `\r\n` and lone `\r` become `\n`; all other bytes, including indentation and trailing spaces, are preserved. An unterminated raw string is `E0004`.
- `Text` literals are UTF-8. `Bytes` values use `Bytes.from_utf8("...")` for UTF-8 input or the single-line byte string `b"..."`, which contains only ASCII characters and `\xNN` escapes. A non-ASCII character or any other escape in `b"..."` is `E0004`.

## 4.5 Statements, blocks, delimiters

- Semicolons terminate `let`, `var`, expression statements, `return`, `break`, and `continue`.
- `let` supports an identifier, `_`, or tuple destructuring pattern, with an optional type and an optional initializer. `let x: T;` is allowed when definite initialization proves a later assignment; `let x = expr;` is the common form. `var` binds one identifier.
- Braces delimit all blocks.
- Braces are mandatory for `if`, `else`, `while`, `for`, `loop`, `match` bodies.
- Parentheses are mandatory around `if`, `while`, `for`, and `match` scrutinees.
- Newlines are whitespace. There is no automatic semicolon insertion.
- A block’s final expression is its value. A block used as a statement does not need a trailing semicolon.

Examples:

```cerulean
if (acct.balance < amount) {
  return Err(BankError.Overdraft { needed: amount - acct.balance });
} else {
  acct.balance -= amount;
}

while (i < xs.len()) {
  i += 1;
}

for (x in xs) {
  print(x);
}

let label = match (status) {
  Status.Ready => "ready",
  Status.Busy { since } => f"busy since {since}",
};
```

## 4.6 Grammar properties

The grammar in [`grammar.ebnf`](grammar.ebnf) is normative for token sequences. The reference parser is a hand-written recursive-descent parser with a Pratt expression parser. The grammar is **not claimed to be LR(1)**; C-like block expressions require contextual statement/expression disambiguation. The language is deterministic because the parser rules below produce exactly one CST for every accepted source and reject the rest with diagnostics.

Properties:

1. **No significant whitespace.** Indentation never changes meaning.
2. **No automatic semicolon insertion.** A missing semicolon is always an error, never a newline-sensitive interpretation.
3. **No angle-bracket generics.** Type arguments use `[]`: `List[T]`, `Map[K, V]`. `<` and `>` are always comparison operators.
4. **No generic turbofish.** Generic call arguments are inferred; there is no `::<T>` form.
5. **No context-sensitive identifiers.** Keywords are reserved. The only contextual words are `include`, `link`, `code`, `end`, the language tags, the contract words `old`, `result`, `implies`, and `mut` after `static` or in raw-pointer types.
6. **One raw lexical mode.** Inside `code LANG ... end LANG`, the body is raw text terminated by a line whose first non-space token is `end` followed by the same language tag. This mode is entered only by `code LANG` and is lexed locally. Multiline raw string literals (`r"..."`) are ordinary literal tokens, not a raw lexical mode.
7. **One declaration syntax per concept.** No alternate function, struct, enum, import, or match syntax.
8. **One statement/expression parse.** The parser uses the context rules in §4.6.1; a block-like construct is either a statement or an expression, never both.

### 4.6.1 Statement/expression disambiguation

A hand-written parser resolves the grammar's block-like constructs with these rules:

1. At the start of a statement, `if`, `match`, `{`, and `unsafe` begin **block statements**, except when the construct is the final item of a block. A final block-like construct is the block's value **expression**. A block-like construct used as a statement never takes a trailing semicolon; if one is present, the parser reports `E0002` with a fix that removes it. This keeps one canonical form. A block-like construct used as the value of a `let`, `return`, argument, or field initializer is an expression and follows that construct's punctuation.
2. In a value context, the same tokens begin **block expressions**. Value contexts include:
   - the right-hand side of `let`, `var`, `const`, and `static`;
   - a `return` value;
   - a call argument;
   - a struct/enum-variant field initializer;
   - a match-arm value;
   - an operand of an operator;
   - an index, field receiver, or assignment right-hand side.
3. A closure uses `|params|` for one or more parameters and `||` for zero parameters. The token `||` is logical OR in expression position and an empty closure parameter list in closure position. After the closing bar, a following `{` is the closure body block; otherwise the body is an expression.
4. A `{ ... }` at the start of a statement is a block statement. A `{ ... }` after a path/expression is a struct-literal postfix. They are distinguished by position, not by lookahead beyond the block.
5. A `?` optional-type suffix is non-associative: at most one `?` may follow a base type. A second `?` is `E0216`.
6. The parser may use one-token lookahead and context. It must not use arbitrary backtracking that could accept multiple CSTs. The formatter shares the same CST definitions.

The grammar file is a production reference; the disambiguation rules are normative and take precedence where the raw EBNF allows both statement and expression derivations.

## 4.7 Mandatory forms

```cerulean
module main;

import config;
import http.request;

pub struct Point {
  pub x: f64,
  pub y: f64,
}

pub enum Shape {
  Circle { r: f64 },
  Rect { w: f64, h: f64 },
}

pub interface Area {
  fn area(self) -> f64;
}

impl Area for Shape {
  fn area(self) -> f64 {
    match (self) {
      Shape.Circle { r } => 3.141592653589793 * r * r,
      Shape.Rect { w, h } => w * h,
    }
  }
}

pub fn clamp(x: i64, lo: i64, hi: i64) -> i64
  requires lo <= hi
  ensures result >= lo && result <= hi
{
  if (x < lo) { return lo; }
  if (x > hi) { return hi; }
  return x;
}
```

Rules:

- `module` is a declaration, not a wrapper. The module path must match the file path under `src/`. `src/http/request.ceru` declares `module http.request;`.
- One file is one module. There are no `mod` items or multiple modules per file.
- `import` binds a module, not symbols. `import http.request;` makes `request` available. If two imports collide, use the full path at the use site. There are no aliases, wildcard imports, or symbol imports.
- There are no re-exports. A symbol’s public path is the module that defines it.
- `pub` is private-by-default opt-in. Fields are private unless marked `pub`.
- `struct` fields are named. There are no tuple structs; newtypes use a named field: `struct UserId { value: u64 }`.
- `enum` variants may have named fields or positional fields. Pattern matching is exhaustive.
- `impl` must be coherent: one implementation of an interface for a type per program. No specialization, no overlapping impls, no orphan impls.
- Type aliases are transparent: `type UserId = u64;`. Use a newtype struct when nominal distinction matters.
- `if`, `match`, and blocks are expressions. Assignment is a statement, not an expression. There is no ternary.

## 4.8 Deliberately absent features

| Absent | Reason |
|---|---|
| Preprocessor, `#include`, `#define` | Unbounded textual context; agents cannot reliably analyze macro expansion. Foreign `include` is declarative and only inside `foreign`. |
| User macros, procedural macros, decorators | Code that is not what it looks like; diagnostics point into generated code; training data cannot teach expansion. |
| Operator overloading | One meaning per operator; no hidden calls. |
| Function overloading | One name, one signature; no overload resolution context. |
| Implicit numeric/string conversions | Silent semantic changes; type mismatches become explicit. |
| Exceptions | Agents over-catch and under-handle; `Result` makes error paths visible. |
| Inheritance | Interfaces plus composition. No fragile base classes or method-resolution order. |
| Null | `Option[T]`; safe references cannot be null. Raw pointers may be null only in `unsafe`. |
| Truthiness | Conditions must be `bool`; `if (x)` where `x` is an integer is an error. |
| `any` / unchecked casts | `unknown` plus checked narrowing; `as?` is checked; `as!` is unsafe. |
| `++`, `--`, ternary `?:` | `+= 1`; `if` expressions. No side effects hidden inside expression forms. |
| ASI / significant whitespace | Mandatory semicolons and braces; newlines never change meaning. |
| Multiline ordinary/interpolated strings | Edit hazard; use explicit joins, a multiline raw string `r"..."`, or an explicitly terminated `code` block. |
| Mutable globals / top-level statements | No initialization-order bugs or hidden state. `static` is immutable; `static mut` is unsafe. |
| Build scripts / arbitrary compile-time code | Supply-chain and determinism hazard; the manifest is declarative. |
| Re-exports, barrel files, import aliases | One definition path per symbol; grep and impact analysis remain reliable. |
| Default arguments, varargs | One call shape; use an option struct or a slice. |
| Reflection, `eval`, runtime field discovery | Static analyzability; `dyn` and `unknown` are the only runtime boundaries. |
| Implicit `unsafe` propagation | Every foreign call, raw-pointer operation, and asm block needs an `unsafe "reason"` block. |

## 4.9 Attributes

Attributes are a closed set, not macros. An unknown attribute is an error. Attributes may appear before the module declaration, items, and declarations. A module-level attribute applies to the module scope unless a narrower item attribute overrides it where the attribute permits nesting.

| Attribute | Meaning |
|---|---|
| `@cfg(key = "value", ...)` | Conditional compilation. Keys: `target_arch`, `target_os`, `target_family`, `feature`, `debug`, `test`. No arbitrary environment variables. |
| `@repr("C")` | C-compatible layout for structs/enums used across FFI. |
| `@derive(Eq, Ord, Hash, Clone, Debug, Default, Copy)` | Closed-set generated implementations. `Copy` only for POD types with no `Drop`. |
| `@no_alloc` | Function/module performs no heap allocation. |
| `@no_panic` | Function/module cannot panic. |
| `@pure` | No capabilities, unsafe, I/O, mutable global state, allocation, or panic. |
| `@fastmath` | Opt into floating-point relaxations (FTZ/DAZ, FMA contraction, reassociation) for the annotated function or the module contents. Recorded in the build certificate and reports; not implied by `--release`. |
| `@unchecked("reason")` | Contract checking may be elided; audited. |
| `@inline`, `@cold` | Optimization hints. |
| `@deprecated("message")` | Deprecation diagnostic at use sites. |
| `@must_use` | Ignoring the result is a warning/error. |
| `@allow(W####, "reason")` | Suppress a specific `W####` warning with an audited reason. Blanket allows and suppressing errors are not permitted. |

`@cfg` is evaluated from the target, profile, and manifest-declared features. It must be deterministic. `ceru context` reports active cfg values.

## 4.10 Canonical format

Cerulean has one formatter and no configuration.

- Four-space indentation; no tabs.
- K&R braces: `fn f() {`, `} else {`.
- One statement per line; maximum width 100 columns.
- Trailing commas in multiline parameter, field, variant, argument, and pattern lists.
- Mandatory parentheses and braces as above.
- Comments preserved and attached; doc comments stay with their item.
- Imports sorted by module path; declarations are not reordered.
- No alignment padding, no tabs, no optional blank-line policy beyond one blank line between items.

`ceru fmt` is deterministic, semantics-preserving, and idempotent:

\[
\operatorname{fmt}(\operatorname{parse}(\operatorname{fmt}(s))) = \operatorname{fmt}(s)
\]

`ceru fmt --check` is part of `ceru verify`. `ceru build --release` and CI require canonical form. The compiler accepts non-canonical form while editing, but the final gate rejects it.

There is no standalone `ceru hash` command. `ceru diff --semantic` compares ASTs, not lines, while content-addressed hashes are exposed by `ceru identity` (`program_hash`, `artifact_hash`, and per-symbol hashes), `ceru slice` interface hashes, and the `source_hash`/`artifact_hash` recorded with `ceru checkpoint`. Together these let an agent distinguish formatting churn from a behavior change.

## 4.11 Visibility and scoping

- Items are private by default. `pub` exposes them from the module.
- There is no `pub(crate)` or `pub(super)`; the module is the visibility unit.
- Local variables must be declared before use.
- Shadowing is forbidden: a local may not reuse the name of a local, parameter, or item in an enclosing scope. The compiler reports the previous definition and suggests a rename.
- Unused locals and parameters, unused imports, dead items, and unreachable code are errors, not warnings (`E0112`, `E0115`, `E0116`). Use `_` for an intentionally unused binding; otherwise remove or use the item. `@allow` suppresses only `W####` warnings and cannot suppress these errors.
- Every code path must return a value or diverge. Missing return is a compile error.
- Definite initialization is checked: `let x: T;` may be declared without a value, but it must be assigned before any use.

## 4.12 Lexical raw blocks

`code LANG ... end LANG` is the only raw lexical mode.

```cerulean
code C
  int add(int a, int b) { return a + b; }
end C
```

Rules:

- `LANG` is one of `C`, `C++`, `Rust`, `Asm`.
- The opening token sequence is `code` followed by the language tag on the same line.
- The body is raw UTF-8 text.
- The block ends at the first line whose first non-space token is `end` followed by the same language tag and then end-of-line.
- The body may contain braces, comments, strings, preprocessor directives, and blank lines. It is not parsed as Cerulean.
- The compiler maps foreign diagnostics to the raw block’s file/line offsets.
- The block is not a string literal. It cannot be interpolated.

This mode is intentionally narrow. There is no general heredoc or embedded language. Multiline raw string literals (§4.4) are tokens rather than raw lexical modes; `code LANG` remains restricted to foreign code blocks.

**Lean formalization.** The deterministic token classifier/scanner, raw-string LF normalization, one-token disambiguation rules, concrete type parser, and canonical formatter are machine-checked in `spec/lean/Cerulean/Lexer.lean`, `Parser.lean`, and `Formatter.lean` (`lexStep_unique`, `lexRun_unique`, `parseType_unique`, `disambiguate`, `formatLayout_idempotent`, `formatLayout_preserves_tokens`). The Lean project is normative (Chapter [`12-formal-core.md`](12-formal-core.md)).
