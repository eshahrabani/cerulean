# Qwen4 inference engine in pure Cerulean

A from-scratch native LLM inference engine written only in Cerulean, using the
self-hosted compiler's C-free x86-64 machine backend. No C, C++, Rust, Python,
assembler, linker, or libc participates in the build; the pure-Cerulean CPU
path requires no external libraries at runtime. When an NVIDIA CUDA driver and
a supported GPU are present, the engine automatically loads the system driver,
JIT-compiles embedded PTX matvec kernels, and offloads quantized matrix
products to the GPU while keeping the CPU path as a transparent fallback. Model
weights are read directly from a GGUF file with Linux syscalls.

> Scope note: this example is an application prototype, not conformance
> evidence. Its machine-backend `Raw.*` intrinsics and absolute CUDA driver
> `link` path predate the declared intrinsic/ABI rules in spec chapter 10 and
> Appendix D and do not satisfy that tightening yet. The pure-Cerulean CPU
> path exercises the current machine backend without those GPU paths.

## Build and run

```bash
./ceru build examples/qwen4_infer --out build/qwen4_infer

# Greedy completion from a text prompt.
./build/qwen4_infer --model /path/to/model.gguf --prompt "Hello" --max-tokens 16

# ChatML wrapper for the same model.
./build/qwen4_infer --model /path/to/model.gguf --prompt "Hello" --chat --max-tokens 16

# Direct token IDs, deterministic sampling, or tokenizer-only inspection.
./build/qwen4_infer --model /path/to/model.gguf --ids 9419 --max-tokens 8 --verbose
./build/qwen4_infer --model /path/to/model.gguf --ids 9419 --max-tokens 8 --temp 1.0 --top-k 20 --top-p 0.95 --seed 42
./build/qwen4_infer --model /path/to/model.gguf --tokenize --prompt "Hello, world!"

# Dump the float32 logits of the last prefill position and exit.
./build/qwen4_infer --model /path/to/model.gguf --ids 0 --max-tokens 0 --logits /tmp/logits.bin
```

`--model` defaults to a developer-local Qwen4-35B-A3B AD-Q4_K_M GGUF path;
pass `--model` for any other file. Supported flags:

| Flag | Meaning |
|---|---|
| `--model PATH` | Qwen4 `qwen4exp` GGUF file (mmap'd read-only). |
| `--prompt TEXT` | Raw completion prompt (or a positional argument). |
| `--ids a,b,c` | Feed explicit token IDs instead of tokenizing text. |
| `--chat` | Wrap the prompt in Qwen ChatML (`im_start`/`im_end`). |
| `--indexer-top-k N` | Override the QSA indexer selection budget (defaults to the GGUF metadata value). |
| `--max-tokens N` | Number of tokens to generate (default 16). |
| `--max-seq N` | Sequence capacity; grown automatically to fit prompt + output. |
| `--temp F` | Sampling temperature; `0` (default) is greedy argmax. |
| `--top-k N` | Top-k candidates for sampling (default 20, capped at 256). |
| `--top-p F` | Nucleus probability cutoff (default 0.95). |
| `--seed N` | Deterministic sampling seed (default 1). |
| `--logits FILE` | Write the last prefill position's float32 logits. |
| `--no-gpu` | Disable automatic GPU acceleration and use the CPU path. |
| `--tokenize` | Print the prompt's token IDs and exit. |
| `--verbose` | Print generated token IDs to stderr. |

## Implemented model pipeline

- **GGUF v3 reader**: streaming metadata parser, tensor directory, 32-byte data
  alignment, `mmap`-backed weights, and tokenizer metadata (tokens, token types,
  merges, PLE hash constants).
- **Quantization**: exact dequantization for F32, BF16, Q5_0, Q8_0, Q4_K, Q5_K,
  and Q6_K, plus exact FP16 scale conversion.
- **Tokenizer**: Qwen4 byte-level BPE with the qwen35/qwen4 pre-tokenization
  rules, real merge ranks from `tokenizer.ggml.merges`, whole-piece
  `ignore_merges` lookup, and control-token matching.
- **Automatic GPU acceleration**: at startup the engine probes for the system
  CUDA driver (`/usr/lib/x86_64-linux-gnu/libcuda.so.1`) and a usable device. If
  available, it dynamically loads the driver, JIT-compiles embedded PTX kernels
  for F32, Q8_0, Q4_K, Q5_K, and Q6_K matvecs, caches dense weights in VRAM up
  to a budget derived from `cuMemGetInfo`, and streams routed-expert slices
  through a reusable staging buffer. If the driver, device, kernels, or memory
  are unavailable, or when `--no-gpu` is passed, execution transparently falls
  back to the pure-Cerulean CPU path. No CUDA toolkit or build-time dependency
  is required.
- **Forward pass** for `qwen4exp`:
  - hyper-connection residual streams (grouped RMSNorm, rank-256 down/up
    projections, injection gates, final head mixer);
  - gated delta-net linear-attention layers (causal conv, L2-normalized Q/K,
    exponential decay gate, delta-rule recurrent state, sigmoid-gated output
    norm);
  - full GQA attention layers (interleaved Q/gate projection, per-head Q/K
    RMSNorm, partial NeoX RoPE, causal KV cache, sigmoid output gate), plus
    the sparse QSA indexer: pooled 4-token indexer keys, RMSNorm and
    block-start RoPE, ReLU head scores, whole-block plus tail top-k selection,
    and attention over the selected cells;
  - 256-expert top-8 MoE (softmax router with top-8 renormalization, routed
    SwiGLU experts, sigmoid-gated shared expert);
  - PLE n-gram hash embedding layer (64-bit hash with per-head tables, grouped
    norms, signed-sqrt sigmoid gate, dilated causal conv);
  - tied-vocabulary output head (Q8_0, 248,320 tokens) and greedy/random
    sampling.
- **Parallelism**: the engine's structured `Spawn` tasks split large matrix
  products and the 8 routed experts across threads while keeping each output
  row and scratch buffer disjoint; joins are deterministic and return
  bit-identical logits to the sequential path.

## Verification and limits

The 8-token greedy continuation for token `0`, the prompt `"Hello"`, and the
prompt `"The quick brown fox"` was checked token-for-token against the
`qwen4exp` graph in `llama.cpp` on the same weights. Logits match to float
rounding (cosine similarity > 0.999). Tokenization was checked against the
Qwen4 tokenizer on ASCII, multilingual, combining-mark, and emoji inputs.

With the model's 2,048-token indexer budget the first 2,051 positions select
every token and take the dense path; beyond that, the top
`min(n_kv, top_k + 3)` scored cells are selected, with ties broken by ascending
cell index (whole blocks, the incomplete tail, and any partially selected
boundary block). The sparse path can be exercised at short sequence lengths
with `--indexer-top-k N` (for example, `--indexer-top-k 4`). The CLI caps
`--max-seq` at 32,768 for memory sanity. The output head is evaluated at every
generated token. On the 20-thread development host (RTX 3080 10 GB, model
`Qwen4-35B-A3B-Uncensored-AD-Q4_K_M.gguf`), eight greedy tokens for `"Hello"`
take 2.8 seconds with automatic GPU acceleration and 8.6 seconds with
`--no-gpu` (the pre-optimization CPU path took 15.4 seconds). GPU and CPU
logits differ by about 1e-5 absolute and greedy token sequences match.
