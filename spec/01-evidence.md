# 01 — Evidence

This chapter is informative rationale, not normative semantics. It records the evidence that motivated the design. The full reference list is in [`appendix-c-references.md`](appendix-c-references.md).

## 1.1 What the research says

| Evidence | Implication | Cerulean response |
|---|---|---|
| Capable code agents usually reach the right code but produce the wrong patch. In a 16,758-trajectory study, 60–69% of capable-model failures reached and edited the correct functions yet still failed; “Coherence Collapse” was 39.7% of edit-quality failures, including correct patches later overwritten. ([Kim et al., 2026](https://arxiv.org/abs/2603.24631)) | The bottleneck is edit quality and trajectory coherence, not localization alone. | Local reasoning, canonical formatting, semantic diffs, impact analysis, verified checkpoints, one-command verification, no macros or hidden generated code. |
| Type-constrained decoding reduces compilation errors by more than half and improves functional correctness in synthesis, translation, and repair tasks. ([Mündler et al., PLDI 2025](https://arxiv.org/abs/2504.09246)) | Types can constrain generation, not just document code. | Sound optional annotations, mandatory signatures, compiler-exposed type/borrow state, no `any`. |
| In an 86,726-error corpus across compiled languages, missing imports and type mismatches dominated failures. Rust had the largest compile-failure count; incompatible parameter types were 43.4% of Rust compilation errors. ([Nogueira et al., 2026](https://arxiv.org/abs/2608.00661)) | Explicit interfaces and import rules matter more than clever syntax. | Qualified module imports, no re-exports or aliases, mandatory signatures, machine fixes for missing imports and type mismatches. |
| Rust ownership and lifetimes are a documented usability burden; even experienced users struggle with lifetime errors. ([CMU multimodal Rust study](https://kilthub.cmu.edu/articles/conference_contribution/A_Multimodal_Study_of_Challenges_Using_Rust/22277326)) | A Rust-like safety model must remove lifetime syntax, not merely rename it. | shared borrow/`inout`/`take` modes; second-class views; no lifetime annotations; no returned borrows. |
| Token efficiency varies by up to 2.6× across languages; an AI-oriented Python grammar reduces tokens 8.6–34.7% without changing the AST. ([Alderson, 2026](https://martinalderson.com/posts/which-programming-languages-are-most-token-efficient/); [Sun et al., ISSTA 2024](https://arxiv.org/abs/2404.16333)) | Tokens matter, but token reduction alone does not guarantee correctness. | Concise C-like surface, `[]` generics, local inference, ASCII lexemes, tokenizer study in the evaluation protocol. |
| In one multi-language agent benchmark, dynamic languages were cheapest on small tasks, while TypeScript’s checker gave a measurable edge on hard tasks despite agents using `any`; Rust was best on easy tasks but most expensive and degraded most on hard tasks. ([Chen, 2026](https://blog.kunchenguid.com/p/evaluating-the-effectiveness-of-programming)); ([mame, 2026](https://github.com/mame/ai-coding-lang-bench)) | The language must be cheap for easy tasks and strong on hard tasks; mandatory gates must not create slow build loops. | Optional local annotations, mandatory public boundaries, fast incremental checking, one build/check pipeline, no separate linter/bundler. |
| Agents often work without an LSP, from individual files or snapshots. They dislike macros, aliases, barrel files, re-exports, and hidden context; they rely on grep and local reasoning. ([Ronacher, 2026](https://lucumr.pocoo.org/2026/2/9/a-language-for-agents/); [Haupt, 2026](https://davi.sh/blog/2026/02/markov-ideas)) | Context economy and greppability are language features. | One module per file with path-defined names, no re-exports, no aliases, no macros, `ceru context`, `ceru impact`, JSON diagnostics. |
| TypeScript’s unsoundness comes from `any`, assertions, unchecked indexing, and optional strictness; `tsc` still catches crash-class bugs when it is a mandatory gate. ([TypeScript unsoundness](https://effectivetypescript.com/2021/05/06/unsoundness)) | Optional checking is worse than optional annotations. | Optional annotations, mandatory checking. `unknown` instead of `any`. `ceru run` refuses ill-typed code. |
| C++/Rust interop is a multi-year design problem; Carbon treats C++ compatibility as a language program, and the C ABI is the common interop layer. ([Carbon interop](https://docs.carbon-lang.dev/docs/design/interoperability/philosophy_and_goals.html); [Rust interop map](https://goals.rust-lang.org/2026/interop-problem-map.html)) | Do not promise a full C++ ABI in v0.1. | C-ABI-first foreign islands; C++/Rust wrapped by shims; no exceptions or panics across boundaries; native foreign code is explicitly trusted or sandboxed. |
| Grammar-constrained decoding can enforce syntax; type-constrained decoding can enforce well-typedness. ([Park et al., ICML 2025](https://proceedings.mlr.press/v267/park25l.html); Mündler et al.) | The compiler can expose more than diagnostics to a decoder. | Machine-readable grammar and `valid_next` queries exposing grammar state, valid categories, expected types, symbols, and borrow state. |

## 1.2 Caveats

The evidence is early and noisy:

- Agent benchmarks have high run-to-run variance, small task sets, and contamination risk.
- A benchmark may reward partial credit and hide failures on hard tasks.
- Token counts depend on the tokenizer and change with model releases.
- “Static typing helps” is task-dependent: one benchmark found dynamic languages cheaper on small tasks, while TypeScript helped on hard tasks.
- Training-data familiarity can dominate syntax effects. A new language starts with no corpus.
- Type-constrained decoding is demonstrated on TypeScript and small programs, not on a new systems language.
- Interop studies document problems; they do not prove a particular C ABI design is sufficient.
- Rust usability studies show friction; they do not prove that removing lifetimes is net beneficial for every workload.

Cerulean’s evaluation protocol is designed to test these claims, not assume them. The language must be willing to lose.

## 1.3 Design consequences

The evidence produces seven concrete consequences:

1. **Do not make the agent read the whole repository.** Provide context packets, impact analysis, and stable symbol paths.
2. **Do not hide behavior in macros or generated code.** The source must mean what it says.
3. **Do not make types optional to check.** Make annotations optional, checking mandatory.
4. **Do not use lifetimes as the user-facing safety mechanism.** Use explicit modes and second-class borrows.
5. **Do not make the agent discover five tools.** Provide one verification gate with one structured result.
6. **Do not let formatting churn consume the agent’s budget.** Canonical form and semantic diff.
7. **Do not treat foreign code as safe by default.** Make the trust boundary explicit and sandboxable.

## 1.4 Open research questions

These are measured, not assumed:

- Does removing lifetime annotations reduce agent repair turns versus Rust on ownership-heavy tasks?
- Does a mandatory public signature rule improve API correctness enough to justify its token cost?
- Does capability plumbing save security defects without making small tasks too expensive?
- Do structured fixes reduce repair turns compared with prose diagnostics?
- Does canonical formatting reduce diff churn and Coherence Collapse?
- Does a C-ABI-only foreign boundary outperform “seamless” C++ interop for agent-authored wrappers?
- Does a familiar C-like surface transfer enough from pretraining to offset Cerulean’s absence from the corpus?
- Can a compiler-exposed `valid_next` API materially reduce syntax and type errors with existing models?

The evaluation in [`13-evaluation.md`](13-evaluation.md) is built around these questions.
