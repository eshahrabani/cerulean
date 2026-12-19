# Cerulean standard library guide

The standard library is 27 pure-Cerulean modules under `stdlib/src/std/`.
Import by module path and call through the last segment:

```cerulean
import std.math;
import std.text;

fn main(_caps: Caps) {
    print(f"{math.sqrt(9.0)} {text.trim("  hi  ")}");
}
```

The library is never injected implicitly. Only `std.raw` and `std.platform`
declare `foreign "intrinsic"` blocks; all other modules are source Cerulean.
For every public signature, contract, and type definition, see the generated
[`STDLIB_API.md`](STDLIB_API.md) or call MCP `cerulean_stdlib` with a module
name. This page is the task-oriented map.

## Module map

| Module | Use it for |
|---|---|
| `std.core` | `Ordering`, min/max/clamp, `sign_i64`, `identity[T]`, small text helpers |
| `std.math` | `PI`/`TAU`/`E`, `sqrt`, `pow`, `exp`, `log`, trig, `hypot`, rounding, integer min/max/clamp |
| `std.text` | Join/split helpers, trim, replace, repeat, padding, integer parsing |
| `std.collections` | Slice/list sums, min/max, contains, reverse, fill, map keys |
| `std.sort` | Insertion sort for `i64`/`i32`/`Text`, binary search, sorted check |
| `std.encoding` | Hex encode/decode and padded base64 encode over `Bytes` |
| `std.path` | Join, basename, dirname, extension, stem, separator normalization |
| `std.io` | Print/line/Stdin/Fs convenience wrappers |
| `std.fs` | Capability-explicit read/write/append/scope helpers |
| `std.time` | `Duration` constructors, clock `now`, `sleep`, `elapsed` |
| `std.random` | Bounded integers, shuffle, choose, random bytes over `Rng` |
| `std.env` | Environment `get`, `get_or`, `require`, scoped env |
| `std.args` | Argument index lookup, `has_flag`, `after` flag value |
| `std.proc` | `Proc.run` wrappers, `Output` status/stdout/stderr, scoping |
| `std.interop` | Process-level calls to other language runtimes via `Proc` |
| `std.net` | TCP connect/listen/scope, Conn read/write/close |
| `std.http` | `Url`, request construction, header parsing, `fetch(net, url)` |
| `std.json` | `Json` value enum, parser, stringifier, object/array accessors |
| `std.log` | Clock-stamped stderr logging |
| `std.testing` | Small assertion helpers for tests |
| `std.simd` | Portable scalar vector sums/dots/add/mul/scale/min/max |
| `std.gpu` | Safe `Gpu` capability wrappers with CPU fallback |
| `std.sys` | Capability-aware wrappers for sys services |
| `std.raw` | Low-level intrinsic wrappers (unsafe; avoid in app code) |
| `std.platform` | Declared intrinsic signatures for target profiles (unsafe boundary) |
| `std.gui` | Raster `Canvas`, decorated Wayland windows, drawing, input events, viewport scaling, TrueType fonts, PNG writer |
| `std.media` | Pure container header inspection and deterministic playback model |

## Core, text, collections, sort, path, encoding

```cerulean
module stdlib_text_demo;

import std.collections;
import std.encoding;
import std.path;
import std.sort;
import std.text;

fn main(_caps: Caps) {
    let parts = ["beta", "alpha", "gamma"];
    var list: List[Text] = List.new();
    for (part in parts) {
        list.push(part.clone());
    }
    sort.sort_text(inout list);
    let joined = text.join_list(list, ", ");
    let total = collections.list_sum([10i64, 20i64]);
    let p = path.join("src", "main.ceru");
    let hex = encoding.hex_encode(Bytes.from_utf8("A"));
    print(f"{joined} {total} {p} {hex}");
}
```

Use the real functions listed below:

- `std.text`: `text.join(parts: [Text], separator: Text) -> Text`,
  `text.concat(parts: [Text]) -> Text`,
  `text.join_list(parts: List[Text], separator: Text) -> Text`,
  `text.repeat(value, countusize) -> Text`,
  `text.lines(value) -> List[Text]`, `text.words(value) -> List[Text]`,
  `text.split_lines(value)`, `text.trim/trim_start/trim_end(value) -> Text`,
  `text.replace(value, needle, replacement) -> Text`,
  `text.is_blank(value) -> bool`,
  `text.parse_i64(text) -> Result[i64, ParseError]`,
  `text.parse_u64(text) -> Result[u64, ParseError]`,
  `text.pad_left(value, width, fill) -> Text`, `text.pad_right(...)`,
  `text.prefix(value, count) -> Text`, `text.suffix_from(value, start) -> Text`.
- `std.collections`: `sum_i64([i64]) -> i64`,
  `sum_i32([i32]) -> i32`, `contains_i64([i64], i64) -> bool`,
  `max_i64([i64]) -> Option[i64]`, `min_i64([i64]) -> Option[i64]`,
  `list_sum(List[i64]) -> i64`, `list_max(List[i64]) -> Option[i64]`,
  `list_join(List[Text], sep) -> Text`,
  `reverse_i64(inout List[i64])`, `fill_i64(count, value) -> List[i64]`,
  `map_text_i64(Map[Text, i64]) -> List[Text]`,
  `list_contains_text(List[Text], Text) -> bool`,
  `list_index_of_text(List[Text], Text) -> Option[usize]`.
- `std.sort`: `sort_i64(inout List[i64])`, `sort_i32(inout List[i32])`,
  `sort_text(inout List[Text])`,
  `binary_search_i64([i64], needle) -> usize` (returns length when absent),
  `is_sorted_i64([i64]) -> bool`.
- `std.path`: `join`, `basename`, `dirname`, `extension`, `stem`,
  `normalize_separators`.
- `std.encoding`: `hex_encode(Bytes) -> Text`,
  `hex_decode(Text) -> Result[Bytes, ParseError]`,
  `base64_encode(Bytes) -> Text`.
- `std.core`: `Ordering` (`Less`/`Equal`/`Greater`), `MIN_I64`, `MAX_I64`,
  `MIN_I32`, `MAX_I32`, `identity[T]`, `compare_i64`, `compare_text`,
  `min_i64`, `max_i64`, `clamp_i64`, `is_even`, `sign_i64`, `text_empty`,
  `repeat_text`.

## Math, SIMD, GPU

- `std.math`: `PI`, `TAU`, `E`, `floor`, `ceil`, `round`, `sqrt`, `exp`, `log`,
  `sin`, `cos`, `tan`, `atan`, `atan2`, `pow`, `hypot`, `abs_i64`,
  `min_i64`, `max_i64`, `clamp_i64` (requires `lo <= hi`), `degrees`,
  `radians`, `sinh`, `cosh`, `tanh`. All are pure Cerulean with no host math
  binding.
- `std.simd`: `sum_f32`, `sum_f64`, `dot_f32`, `dot_f64`, `add_f32`, `add_f64`,
  `mul_f32`, `mul_f64`, `scale_f32`, `scale_f64`, `max_f64`, `min_f64`.
  Scalar reference semantics; IEEE-754 reduction order is left-to-right.
- `std.gpu`: `Buffer { len: usize, data: List[f32] }`; `available(gpu)`,
  `scope(gpu, bytes)`, `alloc(gpu, len)`, `free(gpu, buffer)`,
  `upload(gpu, inout buffer, [f32])`, `download(gpu, buffer)`, `sum`, `dot`,
  `relu`. B0 uses deterministic CPU fallback storage; no implicit driver/device
  probing.

## JSON

```cerulean
module json_demo;

import std.json;

fn main(_caps: Caps) -> Result[(), dyn Error] {
    let raw = "{\"name\":\"ada\",\"port\":8080,\"tags\":[\"a\",\"b\"]}";
    let parsed = try json.parse(raw);
    let name = match (json.get(parsed, "name")) {
        Some(json.Json.Text { value: text_value }) => text_value,
        _ => "missing",
    };
    let port = match (json.get(parsed, "port")) {
        Some(json.Json.Int { value: number }) => number,
        _ => -1,
    };
    let second_tag = match (json.get(parsed, "tags")) {
        Some(json.Json.Array { items }) => match (items.get(1)) {
            Some(json.Json.Text { value: tag }) => tag,
            _ => "",
        },
        _ => "",
    };
    print(f"{name}:{port}:{second_tag}");
    print(json.stringify(parsed));
    return Ok(());
}
```

- `json.Json`: `Null`, `Bool { value: bool }`, `Int { value: i64 }`,
  `Float { value: f64 }`, `Text { value: Text }`,
  `Array { items: List[Json] }`, `Object { fields: Map[Text, Json] }`.
- `json.parse(text) -> Result[Json, JsonError]` where
  `JsonError { message: Text, position: usize }`.
- `json.stringify(value) -> Text`, `json.get(value, key) -> Option[Json]`,
  `json.at(value, index) -> Option[Json]`.
- Pattern bindings must not shadow existing locals (`E0105`); rename bindings
  as shown (`text_value`, `number`, `tag`) when parsing multiple fields.

## Filesystem, IO, environment, args, stdin

```cerulean
module filesystem_demo;

import std.fs;

fn main(caps: Caps) -> Result[(), dyn Error] {
    let area = try fs.scoped(caps.fs, "build");
    try fs.write_text(area, "demo.txt", "hello\n");
    let content = try fs.read_text(area, "demo.txt");
    print(f"{content.byte_len()}");
    return Ok(());
}
```

Note the import binds the module name `fs`; naming a local `fs` would be
shadowing (`E0105`). Use the module-qualified calls (`fs.read_text(area, ...)`)
or the capability methods (`caps.fs.read_text(...)`) consistently.

- Direct methods: `caps.fs.read_text(path)`, `write_text(path, data)`,
  `append_text(path, data)`, `open(path, mode)`, `scope(root)`.
  The `std.fs` wrappers take the capability as the first argument; you can use
  either style but keep imports and locals from colliding (`E0105`).
- `std.io`: `io.println[T]`, `io.eprintln[T]`, `io.read_line(stdin)`,
  `io.read_stdin(stdin)`, `io.read_text(fs, path)`, `io.write_text(fs, path, value)`,
  `io.read_or(fs, path, fallback)`, `io.require_text(fs, path)`,
  `io.lines_to_text(lines)`.
- `std.env`: `env.get(env, key) -> Option[Text]`,
  `env.get_or(env, key, fallback) -> Text`,
  `env.require(env, key) -> Result[Text, ParseError]`,
  `env.scoped(env, keys) -> Env`.
- `std.args`: `args.values(args) -> [Text]`,
  `args.get(args, index) -> Option[Text]`,
  `args.has_flag(args, "--flag") -> bool`,
  `args.after(args, "--flag") -> Option[Text]`.
- `std.proc`: `proc.run(proc, program, argument_list) -> Result[Output, ProcError]`,
  `proc.success(output) -> bool`, `proc.stdout(output) -> Text`,
  `proc.stderr(output) -> Text`, `proc.scoped(proc, allowed) -> Proc`.
  In B0 use absolute program paths (for example `"/bin/echo"`) and
  `--link-c` / MCP `link_c: true` for output capture; the C-free machine
  runtime does not implement process pipes.
- `std.interop`: `interop.call`, `interop.call_text`, `interop.succeeded`
  (thin process interop helpers over `Proc`).
- `std.stdin`: use `caps.stdin.read_line() -> Result[Text, IoError]`,
  `caps.stdin.read_all() -> Result[Bytes, IoError]`; `FakeStdin` gives empty
  input.

## Time, randomness, logging

- `std.time`: `time.nanos(u64)`, `micros`, `millis`, `seconds`, `minutes`
  build `Duration { nanos: u64 }`; `time.now(clock) -> Instant`,
  `time.sleep(clock, duration)`, `time.elapsed(start, end) -> Duration`.
  `Instant` has `nanos: u64`.
- `std.random`: `random.next_bounded(rng, bound: u64) -> u64` (requires
  `bound > 0`), `random.shuffle_i64(rng, inout List[i64])`,
  `random.choose(rng, count: usize) -> usize` (requires `count > 0`),
  `random.bytes(rng, count) -> Bytes`.
- `std.log`: `log.write(clock, level, message)`, `log.info(clock, message)`,
  `log.warn`, `log.error` write `[<instant nanos>] <LEVEL> <message>` to
  stderr.

## Networking and HTTP

- `std.net`: `connect(net, address) -> Result[Conn, NetError]`,
  `listen(net, address) -> Result[Listener, NetError]`,
  `scope(net, host, port) -> Result[Net, NetError]`,
  `endpoint(host, port) -> Text`, `is_loopback(host) -> bool`,
  `write_text(conn, value)`, `write_bytes(conn, bytes)`,
  `read_text(conn)`, `read_bytes(conn, limit)`, `close(conn)`,
  `accept(listener)`, `close_listener(listener)`.
- `std.http`: `Url { scheme, host, port, path, query }` (all fields `pub`);
  `DEFAULT_HTTP_PORT`, `DEFAULT_HTTPS_PORT`; `http_url(host, path)`,
  `https_url(host, path)`, `url(...)`, `with_query(url, query)`,
  `request_line(method, target)`, `host_header(target)`,
  `request(method, target, headers, body)`, `get(target)`,
  `post(target, content_type, body)`, `status_line(response)`,
  `header_value(response, name) -> Option[Text]`,
  `fetch(net, target) -> Result[Text, NetError]` (connect, write GET, read,
  close).
  B0 `fetch` is plain HTTP/1.1 over `Net`; there is no TLS engine in the
  standard library (the `https_url` helper only fills URL defaults).
- **B0 machine-runtime networking:** sockets accept loopback `host:port`
  endpoints and `Conn.read_text` returns one read per call; use a host C
  backend (`--link-c`/`--backend c`) or a local server for richer behavior.
- Example shape:

```cerulean
module http_demo;

import std.http;

fn main(caps: Caps) -> Result[(), dyn Error] {
    let target = http.http_url("127.0.0.1", "/health");
    let response = try http.fetch(caps.net, target);
    print(http.status_line(response));
    return Ok(());
}
```

## Testing, GUI, media, unsafe boundaries

- `std.testing`: `assert_true`, `assert_false`, `assert_eq_i64`,
  `assert_eq_text`, `assert_ne_i64`.
- `std.gui`: software raster and native Wayland windows in one module.
  `Canvas { width, height, pixels: List[u32] }`; `new_canvas`, `clear`,
  `canvas_rect`, `canvas_round_rect`, `canvas_line`, `canvas_circle`,
  `canvas_text`, `canvas_text_center`, `save_png(fs, path, c) -> bool`, and
  `crop_png` render or export offscreen software canvases. Window handles come
  from `init(title, width, height)` (software framebuffer) or
  `open(net, env, title, width, height) -> Result[u64, GuiError]` (live Wayland
  xdg-shell window with wl_shm buffers, pointer/keyboard input, and a software
  cursor). Both support `poll`, `should_close`, `begin`, `end`, `rect`,
  `image`, `round_rect`, `circle`, `line`, `text`, `text_center`, `width`,
  `height`, `set_viewport(logical_width, logical_height)`, `mouse_x/y`,
  `mouse_down`, `take_key`, `scroll_y`, `click_x/y`, `wait`, `set_title`,
  `set_min_size`, `set_maximized`, `set_fullscreen`, `request_close`, `close`,
  `present`, and `save_screenshot(fs, path, handle)`. Wayland windows also
  provide a client-side titlebar with minimize, maximize, and close controls;
  dragging the titlebar moves the window, edge presses call
  `begin_resize(handle, edges)` internally, and `begin_move`, `minimize`, and
  `is_maximized` are exposed for custom chrome. `preferred_buffer_scale` is
  honored for HiDPI output. `load_font(fs, handle, path) -> bool` loads a
  TrueType `.ttf` font (`glyf` outlines rasterized with antialiasing, including
  composite glyphs); `load_default_font(fs, handle) -> bool` tries DejaVu Sans,
  Liberation Sans, Lato, Ubuntu, FreeSans, Noto Sans, and Arial. Without a
  loaded font, window text uses the built-in 5×7 bitmap font. `set_viewport`
  scales drawing and pointer coordinates uniformly with letterboxing, so apps
  can lay out in logical units and resize live. `EVENT_*` constants are `u64`
  (`EVENT_RESIZE` for size changes, `EVENT_REDRAW` for titlebar/hover/title
  repaint requests). Headless use needs no display server; Wayland mode
  requires `WAYLAND_DISPLAY` and `XDG_RUNTIME_DIR` and uses only `std.platform`
  host-memory/descriptor primitives plus the `Net` and `Env` capabilities.
  `examples/vlc_cerulean/` is the full Wayland application example.
- `std.media`: software media model, not a codec. `Media`, `MediaError`,
  `STATE_*` constants; `load_text(path, content, width, height, headless)`,
  `load(fs, path, width, height, headless)`,
  `play_media/pause_media/resume_media/stop_media/seek_media/set_volume_media/advance_media`,
  plus compatibility handle functions (`open`, `close`, `play`, `pause`,
  `resume`, `stop`, `time`, `duration`, `state`, `seek`, `set_volume`,
  `volume`, `frame_ptr`, `frame_width`, `frame_height`, `has_frame`,
  `lock_frame`, `unlock_frame`, `wait`). It checks WAV/OGG/MP4 headers and
  models playback deterministically without decoding payloads.
- `std.sys`: capability-aware wrappers (`args_values`, `env_get`, `env_scope`,
  `fs_read_text`, `fs_write_text`, `fs_scope`, `clock_now`, `clock_sleep`,
  `random_u64`, `random_fill`, `stdin_line`, `stdin_all`, `net_scope`,
  `proc_scope`, `proc_run`). Useful when you want one import for system access
  while keeping capabilities explicit.
- `std.raw` and `std.platform`: low-level intrinsic wrappers/declarations.
  They are for library/runtime authors and audited unsafe code; application
  code should use the safe wrappers above. There is no ambient `Raw.*`.
  Calling raw intrinsics requires understanding memory, alignment, lifetime,
  and error conventions (`ceru intrinsics --json` lists the registry). The
  machine backend supports a subset of intrinsics; unsupported forms fail with
  `E0613`/`E0809`.

## Standard library conventions

- Functions that mutate take `inout` and are called with `inout` (or with an
  `inout self` receiver); do not try to mutate a shared parameter.
- `Result`-returning APIs use `ParseError`, `IoError`, `ProcError`,
  `NetError`, `GpuError`, or `JsonError`; convert errors with `.map_err(...)`
  when combining APIs at a boundary.
- `Text.len()` counts code points; `Text.byte_len()` counts UTF-8 bytes. Use
  `byte_len` for buffer/length calculations and `chars().len()` for character
  counts.
- In B0, the compiler's checker is conservative about generic inference and
  optional chains; if a stdlib generic call is ambiguous, annotate the binding
  or pass an explicitly typed local.
- Always run `cerulean_check` after adding stdlib calls; exact signatures are
  in [`STDLIB_API.md`](STDLIB_API.md).
