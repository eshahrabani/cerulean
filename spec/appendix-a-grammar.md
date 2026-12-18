# Appendix A — Grammar

## A.1 Normative grammar

The normative grammar is [`grammar.ebnf`](grammar.ebnf). It is written in a parser-generator-friendly EBNF:

- `=` defines a production;
- `|` is alternation;
- `{ ... }` is zero or more;
- `[ ... ]` is optional;
- `( ... )` groups;
- quoted strings are literal tokens;
- lowercase names are nonterminals;
- `ident`, `int`, `float`, `string`, `char`, `raw-string`, `f-string`, and `raw-code` are lexical tokens.

The grammar is a production reference, not an LR(1) claim. C-like block expressions require the contextual disambiguation rules in [`04-lexical-and-syntax.md`](04-lexical-and-syntax.md#461-statementexpression-disambiguation). The reference parser is a hand-written recursive-descent/Pratt parser. A parser generator may be used for analysis, but its conflicts are resolved by the normative disambiguation rules, not by ad hoc precedence hacks. Module declarations may be preceded by closed-set attributes such as `@cfg` and `@fastmath`.

## A.2 Lexical tokens

The lexer:

- skips whitespace and comments between tokens;
- recognizes ASCII identifiers `[A-Za-z_][A-Za-z0-9_]*`;
- recognizes integer/float literals with type suffixes;
- recognizes `"..."`, `b"..."`, `r"..."`, `f"..."`, and `'...'` literals;
- recognizes `?.`, `??`, `..=`, `..`, `->`, `=>`, and the usual operators;
- lexes `r"..."` as a raw string that may span lines and ends at the first following `"`; `\r\n` and lone `\r` inside the literal normalize to `\n`;
- keeps ordinary `"..."`, `b"..."`, and `f"..."` strings single-line; `b"..."` permits only ASCII characters and `\xNN` escapes;
- enters raw mode only after `code LANG` and exits at `end LANG`;
- reports invalid escapes, newlines in ordinary/interpolated strings, and unterminated literals as `E0004`; reports invalid UTF-8 or non-ASCII identifiers as `E0006`.

There is no automatic semicolon insertion and no significant whitespace. Newline is whitespace.

## A.3 Contextual words

`include`, `link`, `code`, `end`, and the language tags `C`, `C++`, `Rust`, `Asm` are contextual inside `foreign` blocks. `old`, `result`, and `implies` are contextual inside contract expressions. `mut` is contextual only in `static mut` and in raw-pointer types (`*mut T`). All other keywords are reserved globally.

`C++` is a single language tag token inside `code`/`end`, not an expression operator.

`"intrinsic"` is a foreign ABI tag, not a keyword or a `code` language tag. A `foreign "intrinsic"` block accepts only function signatures and resolves them against the target intrinsic registry defined in [`10-foreign-and-asm.md`](10-foreign-and-asm.md) §10.14.

## A.4 Expression precedence

The grammar spells expressions as precedence levels, but an implementation should use a Pratt parser. Tightest to loosest:

| Level | Operators/forms | Associativity |
|---|---|---|
| 1 | postfix: call `f(x)`, index `x[i]`, field `x.f`, optional field/method access `x?.f` | left |
| — | `||` is logical OR in expression position and the empty parameter list in closure position | context |
| 2 | prefix: `!`, `-`, `&`, `try`, `await` | right |
| 3 | `as`, `as?`, `as!` | left |
| 4 | `* / %` | left |
| 5 | `+ -` | left |
| 6 | `<< >>` | left |
| 7 | `&` | left |
| 8 | `^` | left |
| 9 | `\|` | left |
| 10 | `< <= > >=` | non-associative |
| 11 | `is` (type test) | non-associative |
| 12 | `== !=` | non-associative |
| 13 | `&&` | left |
| 14 | `\|\|` | left |
| 15 | `??` | right |
| 16 | `..`, `..=` | non-associative |

Assignment (`=`, `+=`, `-=`, `*=`, `/=`, `%=`, `&=`, `|=`, `^=`, `<<=`, `>>=`) is a statement, not an expression. This prevents `if (x = y)` bugs.

`if`, `match`, blocks, and `unsafe` are block-like constructs: in value position they are expressions, and at statement position they are block statements that MUST NOT take a trailing semicolon (`E0002` if present; see [`04-lexical-and-syntax.md`](04-lexical-and-syntax.md#461-statementexpression-disambiguation)). `asm(...)` is an ordinary expression. Other expression statements require a trailing semicolon.

## A.5 Raw foreign blocks

`code LANG` is lexed as raw text until the first line whose first non-space token is `end` followed by the same `LANG` token and then end-of-line.

- The raw body may contain braces, comments, strings, preprocessor directives, and blank lines.
- It is not Cerulean and is not interpolated.
- The compiler records the raw block’s byte span and maps foreign diagnostics to it.
- A missing or mismatched terminator is `E0005`.

## A.6 Grammar conventions for implementers

- Parse into a lossless CST that retains comments, raw blocks, and token spans.
- Build the AST from the CST; the formatter should work from the CST to preserve comments.
- Do not parse expressions with ad-hoc precedence in multiple places. One Pratt parser and one precedence table.
- Treat a struct/enum-variant literal as a postfix `{ field-inits }` on a type/variant path. The type checker restricts the base; the parser stays unambiguous.
- Treat `if`/`match`/block/`unsafe` as both expressions and block statements; the statement form omits the semicolon.
- Treat `break` and `continue` as statements only. There are no loop labels in v0.1.
- Reject a `return` outside a function, `break`/`continue` outside a loop, `await` outside an async function, and `self` outside a method.
- Reject `inout`/`take` in closure parameters unless the closure is immediately called in a context that can enforce the mode; v0.1 does not allow them in closures. Use an explicit function or `move`.

## A.7 Conformance checks

An implementation claiming grammar conformance must:

1. Implement the language defined by `grammar.ebnf` plus the disambiguation rules in §4.6.1.
2. Produce exactly one CST for every accepted source; an ambiguity checker or differential fuzz test must find no two parses.
3. Pass the parser golden tests for all primary forms, declarations, patterns, raw blocks, and single-line versus multiline raw strings, including CRLF normalization.
4. Preserve comments and spans in the CST.
5. Reject the deliberately absent forms in [`04-lexical-and-syntax.md`](04-lexical-and-syntax.md#48-deliberately-absent-features) with the catalogued errors.
6. Parse all files in [`../examples/`](../examples/) or document why an example is illustrative rather than syntactic.
