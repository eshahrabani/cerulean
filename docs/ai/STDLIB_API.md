# Cerulean standard library API reference

Generated from `stdlib/src/std/*.ceru` by `python3 mcp/server.py --print-stdlib-api`.
Function entries show the full signature (including contracts); type entries show
the complete definition. Only `pub` items are listed.

Imports bind the last module segment: `import std.math;` is called as `math.sqrt(x)`.

## `std.args`

Source: `stdlib/src/std/args.ceru`

Command-line argument helpers over the `Args` capability.

### Functions

- `pub fn values(args: Args) -> [Text]`
- `pub fn get(args: Args, index: usize) -> Option[Text]`
- `pub fn has_flag(args: Args, flag: Text) -> bool`
- `pub fn after(args: Args, flag: Text) -> Option[Text]`

## `std.collections`

Source: `stdlib/src/std/collections.ceru`

Slice and collection helpers (sums, extrema, reversal, membership).

### Functions

- `pub fn sum_i64(values: [i64]) -> i64`
- `pub fn sum_i32(values: [i32]) -> i32`
- `pub fn contains_i64(values: [i64], needle: i64) -> bool`
- `pub fn max_i64(values: [i64]) -> Option[i64]`
- `pub fn min_i64(values: [i64]) -> Option[i64]`
- `pub fn list_sum(values: List[i64]) -> i64`
- `pub fn list_max(values: List[i64]) -> Option[i64]`
- `pub fn list_join(values: List[Text], separator: Text) -> Text`
- `pub fn reverse_i64(values: inout List[i64])`
- `pub fn fill_i64(count: usize, value: i64) -> List[i64]`
- `pub fn map_text_i64(values: Map[Text, i64]) -> List[Text]`
- `pub fn list_contains_text(values: List[Text], needle: Text) -> bool`
- `pub fn list_index_of_text(values: List[Text], needle: Text) -> Option[usize]`

## `std.core`

Source: `stdlib/src/std/core.ceru`

Ordering, min/max/clamp, signs, and small text helpers.

### Constants

- `pub const MIN_I64: i64 = -9223372036854775807 - 1;`
- `pub const MAX_I64: i64 = 9223372036854775807;`
- `pub const MIN_I32: i32 = -2147483647 - 1;`
- `pub const MAX_I32: i32 = 2147483647;`

### Enums

**`Ordering`**

```cerulean
pub enum Ordering {
    Less,
    Equal,
    Greater,
}
```


### Functions

- `pub fn identity[T](value: T) -> T`
- `pub fn compare_i64(a: i64, b: i64) -> Ordering`
- `pub fn compare_text(a: Text, b: Text) -> Ordering`
- `pub fn min_i64(a: i64, b: i64) -> i64`
- `pub fn max_i64(a: i64, b: i64) -> i64`
- `pub fn clamp_i64(value: i64, low: i64, high: i64) -> i64`
  - `requires low <= high`
- `pub fn is_even(value: i64) -> bool`
- `pub fn sign_i64(value: i64) -> i64`
- `pub fn text_empty() -> Text`
- `pub fn repeat_text(value: Text, count: usize) -> Text`

## `std.encoding`

Source: `stdlib/src/std/encoding.ceru`

Hex and base64 encoding over `Bytes` / `Text`.

### Functions

- `pub fn hex_encode(value: Bytes) -> Text`
- `pub fn hex_decode(value: Text) -> Result[Bytes, ParseError]`
- `pub fn base64_decode(value: Text) -> Result[Bytes, ParseError]`
- `pub fn base64_encode(value: Bytes) -> Text`

## `std.env`

Source: `stdlib/src/std/env.ceru`

Environment lookups over the `Env` capability.

### Functions

- `pub fn get(env: Env, key: Text) -> Option[Text]`
- `pub fn get_or(env: Env, key: Text, fallback: Text) -> Text`
- `pub fn require(env: Env, key: Text) -> Result[Text, ParseError]`
- `pub fn scoped(env: Env, keys: [Text]) -> Env`

## `std.fs`

Source: `stdlib/src/std/fs.ceru`

Filesystem helpers over the `Fs` capability.

### Functions

- `pub fn read_text(fs: Fs, path: Text) -> Result[Text, IoError]`
- `pub fn read_bytes(fs: Fs, path: Text) -> Result[Bytes, IoError]`
- `pub fn write_text(fs: Fs, path: Text, value: Text) -> Result[(), IoError]`
- `pub fn read_or(fs: Fs, path: Text, fallback: Text) -> Text`
- `pub fn scoped(fs: Fs, path: Text) -> Result[Fs, IoError]`
- `pub fn append_text(fs: Fs, path: Text, value: Text) -> Result[(), IoError]`
- `pub fn read_line_text(fs: Fs, path: Text) -> Result[List[Text], IoError]`

## `std.gpu`

Source: `stdlib/src/std/gpu.ceru`

Optional accelerator wrappers behind the Gpu capability.  The reference
implementation uses deterministic CPU fallback storage and never probes
host drivers or devices implicitly.

### Structs

**`Buffer`**

```cerulean
pub struct Buffer {
    pub len: usize,
    pub data: List[f32],
}
```


### Functions

- `pub fn available(gpu: Gpu) -> bool`
- `pub fn scope(gpu: Gpu, memory_bytes: u64) -> Result[Gpu, GpuError]`
- `pub fn alloc(gpu: Gpu, len: usize) -> Result[Buffer, GpuError]`
- `pub fn free(gpu: Gpu, buffer: Buffer)`
- `pub fn upload(gpu: Gpu, buffer: inout Buffer, values: [f32]) -> Result[(), GpuError]`
- `pub fn download(gpu: Gpu, buffer: Buffer) -> Result[List[f32], GpuError]`
- `pub fn sum(gpu: Gpu, values: [f32]) -> f32`
- `pub fn dot(gpu: Gpu, left: [f32], right: [f32]) -> f32`
- `pub fn relu(gpu: Gpu, values: [f32]) -> List[f32]`

## `std.gui`

Source: `stdlib/src/std/gui.ceru`

Pure Cerulean GUI surface.  The module provides an in-memory raster canvas,
deterministic drawing primitives, and an RGB PNG writer using stored
DEFLATE blocks.  Handles created with `init` render to a software
framebuffer, while handles created with `open` speak the Wayland wire
protocol directly over a local Unix socket and present shared-memory
buffers.  Wayland windows draw a client-side titlebar with minimize,
maximize, and close controls, support titlebar dragging and edge resizing,
honor `preferred_buffer_scale` for HiDPI output, and honor an optional
logical viewport so interfaces scale uniformly with the window.  Windows can
load TrueType `.ttf` fonts (`glyf` outlines, rasterized with antialiasing)
through `load_font` or the common system font search in `load_default_font`.

### Constants

- `pub const EVENT_CLOSE: u64 = 1;`
- `pub const EVENT_MOVE: u64 = 2;`
- `pub const EVENT_PRESS: u64 = 4;`
- `pub const EVENT_RELEASE: u64 = 8;`
- `pub const EVENT_KEY: u64 = 16;`
- `pub const EVENT_SCROLL: u64 = 32;`
- `pub const EVENT_RESIZE: u64 = 64;`
- `pub const EVENT_REDRAW: u64 = 128;`

### Structs

**`GuiError`**

```cerulean
pub struct GuiError {
    pub message: Text,
}
```

**`Canvas`**

```cerulean
pub struct Canvas {
    pub width: usize,
    pub height: usize,
    pub pixels: List[u32],
}
```


### Functions

- `pub fn new_canvas(width: usize, height: usize, background: u32) -> Canvas`
- `pub fn clear(c: inout Canvas, color: u32)`
- `pub fn canvas_rect(c: inout Canvas, x: f64, y: f64, w: f64, h: f64, color: u32)`
- `pub fn canvas_round_rect(c: inout Canvas, x: f64, y: f64, w: f64, h: f64, radius: f64, color: u32)`
- `pub fn canvas_line(c: inout Canvas, x1: f64, y1: f64, x2: f64, y2: f64, color: u32)`
- `pub fn canvas_circle(c: inout Canvas, cx: f64, cy: f64, radius: f64, color: u32)`
- `pub fn canvas_text(c: inout Canvas, x: f64, y: f64, size: f64, color: u32, value: Text)`
- `pub fn canvas_text_center(c: inout Canvas, x: f64, y: f64, w: f64, size: f64, color: u32, value: Text)`
- `pub fn save_png(fs: Fs, path: Text, c: Canvas) -> bool`
- `pub fn crop_png(fs: Fs, path: Text, c: Canvas) -> bool`
- `pub fn init(_title: Text, width: i32, height: i32) -> u64`
- `pub fn open(net: Net, env: Env, title: Text, width: i32, height: i32) -> Result[u64, GuiError]`
- `pub fn poll(handle: u64) -> u64`
- `pub fn should_close(handle: u64) -> bool`
- `pub fn begin(handle: u64, background: u32)`
- `pub fn end(handle: u64)`
- `pub fn rect(handle: u64, x: f64, y: f64, w: f64, h: f64, color: u32)`
- `pub fn image(handle: u64, x: f64, y: f64, w: f64, h: f64, pixels: u64, pixel_width: u32, pixel_height: u32)`
- `pub fn round_rect(handle: u64, x: f64, y: f64, w: f64, h: f64, radius: f64, color: u32)`
- `pub fn circle(handle: u64, x: f64, y: f64, radius: f64, color: u32)`
- `pub fn line(handle: u64, x1: f64, y1: f64, x2: f64, y2: f64, width: f64, color: u32)`
- `pub fn text(handle: u64, x: f64, y: f64, size: f64, color: u32, content: Text)`
- `pub fn text_center(handle: u64, x: f64, y: f64, w: f64, size: f64, color: u32, content: Text)`
- `pub fn width(handle: u64) -> f64`
- `pub fn height(handle: u64) -> f64`
- `pub fn set_viewport(handle: u64, logical_width: f64, logical_height: f64)`
- `pub fn set_min_size(handle: u64, width: i32, height: i32)`
- `pub fn begin_move(handle: u64)`
- `pub fn begin_resize(handle: u64, edges: i32)`
- `pub fn minimize(handle: u64)`
- `pub fn is_maximized(handle: u64) -> bool`
- `pub fn set_maximized(handle: u64, enabled: bool)`
- `pub fn set_fullscreen(handle: u64, enabled: bool)`
- `pub fn mouse_x(handle: u64) -> f64`
- `pub fn mouse_y(handle: u64) -> f64`
- `pub fn mouse_down(handle: u64) -> bool`
- `pub fn take_key(handle: u64) -> u32`
- `pub fn scroll_y(handle: u64) -> f64`
- `pub fn click_x(handle: u64) -> f64`
- `pub fn click_y(handle: u64) -> f64`
- `pub fn wait(milliseconds: u32)`
- `pub fn set_title(handle: u64, title: Text)`
- `pub fn request_close(handle: u64)`
- `pub fn close(handle: u64)`
- `pub fn present(handle: u64)`
- `pub fn save_screenshot(fs: Fs, path: Text, handle: u64) -> bool`
- `pub fn screenshot_to(fs: Fs, path: Text, width: i32, height: i32, background: u32) -> bool`
- `pub fn load_font(fs: Fs, handle: u64, path: Text) -> bool`
- `pub fn load_default_font(fs: Fs, handle: u64) -> bool`

## `std.http`

Source: `stdlib/src/std/http.ceru`

Small, allocation-explicit HTTP/1.1 message model.  The transport remains
the caller's Net/Conn capability; this module owns URL structure, request
encoding, and common header rules so applications do not duplicate them.

### Constants

- `pub const DEFAULT_HTTP_PORT: u16 = 80;`
- `pub const DEFAULT_HTTPS_PORT: u16 = 443;`

### Structs

**`Url`**

```cerulean
pub struct Url {
    pub scheme: Text,
    pub host: Text,
    pub port: u16,
    pub path: Text,
    pub query: Text,
}
```


### Functions

- `pub fn url(scheme: Text, host: Text, port: u16, path: Text, query: Text) -> Url`
- `pub fn http_url(host: Text, path: Text) -> Url`
- `pub fn https_url(host: Text, path: Text) -> Url`
- `pub fn with_query(base: Url, query: Text) -> Url`
- `pub fn request_line(method: Text, target: Url) -> Text`
- `pub fn host_header(target: Url) -> Text`
- `pub fn request(method: Text, target: Url, headers: [Text], body: Text) -> Text`
- `pub fn get(target: Url) -> Text`
- `pub fn post(target: Url, content_type: Text, body: Text) -> Text`
- `pub fn status_line(response: Text) -> Text`
- `pub fn header_value(response: Text, name: Text) -> Option[Text]`
- `pub fn fetch(net: Net, target: Url) -> Result[Text, NetError]`

## `std.interop`

Source: `stdlib/src/std/interop.ceru`

Process-level interoperability through the explicit `Proc` capability.
Programs and interpreters are invoked as binaries with explicit arguments;
no native ABI or host codec/runtime binding is embedded in this module.

### Functions

- `pub fn call(proc: Proc, program: Text, args: [Text]) -> Result[Output, ProcError]`
- `pub fn call_text(proc: Proc, program: Text, args: [Text]) -> Text`
- `pub fn succeeded(proc: Proc, program: Text, args: [Text]) -> bool`

## `std.io`

Source: `stdlib/src/std/io.ceru`

Print and capability-backed input/output wrappers.

### Functions

- `pub fn println[T](value: T)`
- `pub fn eprintln[T](value: T)`
- `pub fn read_line(stdin: Stdin) -> Result[Text, IoError]`
- `pub fn read_stdin(stdin: Stdin) -> Result[Bytes, IoError]`
- `pub fn read_text(fs: Fs, path: Text) -> Result[Text, IoError]`
- `pub fn write_text(fs: Fs, path: Text, value: Text) -> Result[(), IoError]`
- `pub fn read_or(fs: Fs, path: Text, fallback: Text) -> Text`
- `pub fn require_text(fs: Fs, path: Text) -> Result[Text, IoError]`
- `pub fn lines_to_text(lines: [Text]) -> Text`

## `std.json`

Source: `stdlib/src/std/json.ceru`

Recursive JSON value type, parser, stringifier, and accessors.

### Structs

**`JsonError`**

```cerulean
pub struct JsonError {
    pub message: Text,
    pub position: usize,
}
```


### Enums

**`Json`**

```cerulean
pub enum Json {
    Null,
    Bool { value: bool },
    Int { value: i64 },
    Float { value: f64 },
    Text { value: Text },
    Array { items: List[Json] },
    Object { fields: Map[Text, Json] },
}
```


### Functions

- `pub fn parse(text: Text) -> Result[Json, JsonError]`
- `pub fn stringify(value: Json) -> Text`
- `pub fn get(value: Json, key: Text) -> Option[Json]`
- `pub fn at(value: Json, index: usize) -> Option[Json]`

## `std.log`

Source: `stdlib/src/std/log.ceru`

Clock-stamped stderr logging over `Clock`.

### Functions

- `pub fn write(clock: Clock, level: Text, message: Text)`
- `pub fn info(clock: Clock, message: Text)`
- `pub fn warn(clock: Clock, message: Text)`
- `pub fn error(clock: Clock, message: Text)`

## `std.math`

Source: `stdlib/src/std/math.ceru`

Pure Cerulean floating-point math.  Transcendental functions use bounded
range reduction and polynomial methods without native bindings or a host
math runtime.

### Constants

- `pub const PI: f64 = 3.141592653589793;`
- `pub const TAU: f64 = 6.283185307179586;`
- `pub const E: f64 = 2.718281828459045;`

### Functions

- `pub fn floor(x: f64) -> f64`
- `pub fn ceil(x: f64) -> f64`
- `pub fn round(x: f64) -> f64`
- `pub fn sqrt(x: f64) -> f64`
- `pub fn exp(x: f64) -> f64`
- `pub fn log(x: f64) -> f64`
- `pub fn sin(x: f64) -> f64`
- `pub fn cos(x: f64) -> f64`
- `pub fn tan(x: f64) -> f64`
- `pub fn atan(x: f64) -> f64`
- `pub fn atan2(y: f64, x: f64) -> f64`
- `pub fn pow(x: f64, y: f64) -> f64`
- `pub fn hypot(x: f64, y: f64) -> f64`
- `pub fn abs_i64(x: i64) -> i64`
- `pub fn min_i64(a: i64, b: i64) -> i64`
- `pub fn max_i64(a: i64, b: i64) -> i64`
- `pub fn clamp_i64(x: i64, lo: i64, hi: i64) -> i64`
  - `requires lo <= hi`
- `pub fn degrees(radians: f64) -> f64`
- `pub fn radians(degrees_value: f64) -> f64`
- `pub fn sinh(x: f64) -> f64`
- `pub fn cosh(x: f64) -> f64`
- `pub fn tanh(x: f64) -> f64`

## `std.media`

Source: `stdlib/src/std/media.ceru`

Pure Cerulean media model.  Container headers are inspected directly from
bytes and playback is a deterministic state machine; no codec library,
dynamic loader, or native media binding is used.

### Constants

- `pub const STATE_NOTHING: i32 = 0;`
- `pub const STATE_OPENING: i32 = 1;`
- `pub const STATE_BUFFERING: i32 = 2;`
- `pub const STATE_PLAYING: i32 = 3;`
- `pub const STATE_PAUSED: i32 = 4;`
- `pub const STATE_STOPPED: i32 = 5;`
- `pub const STATE_ENDED: i32 = 6;`
- `pub const STATE_ERROR: i32 = 7;`

### Structs

**`MediaError`**

```cerulean
pub struct MediaError {
    pub message: Text,
}
```

**`Media`**

```cerulean
pub struct Media {
    pub path: Text,
    pub format: Text,
    pub duration_ms: i64,
    pub position_ms: i64,
    pub width: u32,
    pub height: u32,
    pub state: i32,
    pub volume: i32,
    pub headless: bool,
    pub video: bool,
    pub has_frame: bool,
}
```


### Functions

- `pub fn load_bytes(path: Text, data: Bytes, width: u32, height: u32, headless: bool) -> Result[Media, MediaError]`
- `pub fn load_text(path: Text, content: Text, width: u32, height: u32, headless: bool) -> Result[Media, MediaError]`
- `pub fn load(fs: Fs, path: Text, width: u32, height: u32, headless: bool) -> Result[Media, MediaError]`
- `pub fn play_media(media: inout Media) -> i32`
- `pub fn pause_media(media: inout Media)`
- `pub fn resume_media(media: inout Media)`
- `pub fn stop_media(media: inout Media)`
- `pub fn seek_media(media: inout Media, milliseconds: i64)`
- `pub fn set_volume_media(media: inout Media, volume: i32)`
- `pub fn advance_media(media: inout Media, delta_ms: i64)`
- `pub fn open(path: Text, width: u32, height: u32, _headless: bool) -> u64`
- `pub fn close(_handle: u64)`
- `pub fn play(_handle: u64) -> i32`
- `pub fn pause(_handle: u64)`
- `pub fn resume(_handle: u64)`
- `pub fn stop(_handle: u64)`
- `pub fn time(_handle: u64) -> i64`
- `pub fn duration(_handle: u64) -> i64`
- `pub fn state(_handle: u64) -> i32`
- `pub fn seek(_handle: u64, _milliseconds: i64)`
- `pub fn set_volume(_handle: u64, _volume: i32)`
- `pub fn volume(_handle: u64) -> i32`
- `pub fn frame_ptr(_handle: u64) -> u64`
- `pub fn frame_width(handle: u64) -> u32`
- `pub fn frame_height(handle: u64) -> u32`
- `pub fn has_frame(_handle: u64) -> bool`
- `pub fn lock_frame(_handle: u64)`
- `pub fn unlock_frame(_handle: u64)`
- `pub fn wait(_milliseconds: u32)`

## `std.net`

Source: `stdlib/src/std/net.ceru`

Capability-preserving networking helpers.  The reference runtime exposes the
POSIX socket primitives behind `Net`; these wrappers keep authority explicit
and make endpoint construction uniform for application code.

### Functions

- `pub fn connect(net: Net, address: Text) -> Result[Conn, NetError]`
- `pub fn listen(net: Net, address: Text) -> Result[Listener, NetError]`
- `pub fn scope(net: Net, host: Text, port: u16) -> Result[Net, NetError]`
- `pub fn endpoint(host: Text, port: u16) -> Text`
- `pub fn is_loopback(host: Text) -> bool`
- `pub fn write_text(conn: Conn, value: Text) -> Result[usize, NetError]`
- `pub fn write_bytes(conn: Conn, value: Bytes) -> Result[usize, NetError]`
- `pub fn read_text(conn: Conn) -> Result[Text, NetError]`
- `pub fn read_bytes(conn: Conn, limit: usize) -> Result[Bytes, NetError]`
- `pub fn close(conn: Conn)`
- `pub fn accept(listener: Listener) -> Result[Conn, NetError]`
- `pub fn close_listener(listener: Listener)`

## `std.path`

Source: `stdlib/src/std/path.ceru`

Portable path string operations.

### Functions

- `pub fn join(base: Text, child: Text) -> Text`
- `pub fn basename(path: Text) -> Text`
- `pub fn dirname(path: Text) -> Text`
- `pub fn extension(path: Text) -> Text`
- `pub fn stem(path: Text) -> Text`
- `pub fn normalize_separators(path: Text) -> Text`

## `std.platform`

Source: `stdlib/src/std/platform.ceru`

Declared compiler/runtime intrinsics for the target profiles.  Callers must
enter an `unsafe "reason"` block and validate pointers, bounds, alignment,
and lifetimes in a safe wrapper.

> Intrinsics are an unsafe, target-specific boundary. Prefer safe
> capability wrappers (`std.fs`, `std.net`, `std.proc`, ...) in application code.

### Functions

- `pub fn load_u8(addr: usize) -> u8` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u8(addr: usize, value: u8)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u16_le(addr: usize) -> u16` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u16_be(addr: usize) -> u16` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u16_le(addr: usize, value: u16)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u16_be(addr: usize, value: u16)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u32_le(addr: usize) -> u32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u32_be(addr: usize) -> u32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u32_le(addr: usize, value: u32)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u32_be(addr: usize, value: u32)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u64_le(addr: usize) -> u64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_u64_be(addr: usize) -> u64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u64_le(addr: usize, value: u64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_u64_be(addr: usize, value: u64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_i8(addr: usize) -> i8` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_i16_le(addr: usize) -> i16` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_i32_le(addr: usize) -> i32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_i64_le(addr: usize) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_i16_le(addr: usize, value: i16)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_i32_le(addr: usize, value: i32)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_i64_le(addr: usize, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_f32_le(addr: usize) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn load_f64_le(addr: usize) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_f32_le(addr: usize, value: f32)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn store_f64_le(addr: usize, value: f64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn f32_from_bits(bits: u32) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn f32_to_bits(value: f32) -> u32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn f64_from_bits(bits: u64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn f64_to_bits(value: f64) -> u64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn ptr_to_addr(ptr: *const u8) -> usize` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn addr_to_ptr(addr: usize) -> *const u8` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn byte_offset(ptr: *const u8, offset: i64) -> *const u8` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn alloc(size: usize) -> *mut u8` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn dealloc(ptr: *mut u8, size: usize)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn atomic_load_u64(ptr: *const u64) -> u64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn atomic_store_u64(ptr: *mut u64, value: u64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn atomic_fetch_add_u64(ptr: *mut u64, value: u64) -> u64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn atomic_compare_exchange_u64(ptr: *mut u64, expected: u64, desired: u64) -> bool` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_alloc(size: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_store_u8(addr: i64, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_load_u8(addr: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_store_u32(addr: i64, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_load_u32(addr: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_store_u64(addr: i64, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_load_u64(addr: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_store_f64(addr: i64, value: f64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_load_f64(addr: i64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_read(fd: i64, addr: i64, count: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_write(fd: i64, addr: i64, count: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_conn_fd(conn: Conn) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_fill_u32(addr: i64, count: i64, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_send_fd(fd: i64, addr: i64, count: i64, pass_fd: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_recv_fd(fd: i64, addr: i64, count: i64, fd_out_addr: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_memfd(size: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_mmap(fd: i64, length: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_munmap(addr: i64, length: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_close(fd: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_set_nonblocking(fd: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn platform_host_sleep_ms(milliseconds: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn alloc_host_bytes(size: i64) -> i64`
- `pub fn store_host_u8(addr: i64, value: i64)`
- `pub fn load_host_u8(addr: i64) -> i64`
- `pub fn store_host_u32(addr: i64, value: i64)`
- `pub fn load_host_u32(addr: i64) -> i64`
- `pub fn read_host_fd(fd: i64, addr: i64, count: i64) -> i64`
- `pub fn write_host_fd(fd: i64, addr: i64, count: i64) -> i64`
- `pub fn conn_host_fd(conn: Conn) -> i64`
- `pub fn store_host_u64(addr: i64, value: i64)`
- `pub fn load_host_u64(addr: i64) -> i64`
- `pub fn store_host_f64(addr: i64, value: f64)`
- `pub fn load_host_f64(addr: i64) -> f64`
- `pub fn fill_host_u32(addr: i64, count: i64, value: u32)`
- `pub fn send_host_fd(fd: i64, addr: i64, count: i64, pass_fd: i64) -> i64`
- `pub fn recv_host_fd(fd: i64, addr: i64, count: i64, fd_out_addr: i64) -> i64`
- `pub fn create_host_shm(size: i64) -> i64`
- `pub fn map_host_fd(fd: i64, length: i64) -> i64`
- `pub fn unmap_host_memory(addr: i64, length: i64)`
- `pub fn close_host_fd(fd: i64)`
- `pub fn set_host_nonblocking(fd: i64) -> i64`
- `pub fn sleep_host_ms(milliseconds: i64)`

## `std.proc`

Source: `stdlib/src/std/proc.ceru`

Process execution wrappers over `Proc`.

### Functions

- `pub fn run(proc: Proc, program: Text, args: [Text]) -> Result[Output, ProcError]`
- `pub fn success(output: Output) -> bool`
- `pub fn stdout(output: Output) -> Text`
- `pub fn stderr(output: Output) -> Text`
- `pub fn scoped(proc: Proc, allowed: [Text]) -> Proc`

## `std.random`

Source: `stdlib/src/std/random.ceru`

Bounded random values, shuffling, and random bytes over `Rng`.

### Functions

- `pub fn next_bounded(rng: Rng, bound: u64) -> u64`
  - `requires bound > 0`
- `pub fn shuffle_i64(rng: Rng, values: inout List[i64])`
- `pub fn choose(rng: Rng, count: usize) -> usize`
  - `requires count > 0`
- `pub fn bytes(rng: Rng, count: usize) -> Bytes`

## `std.raw`

Source: `stdlib/src/std/raw.ceru`

Raw memory and machine-profile operations.  The implementation intrinsics
are declared in this standard-library module and wrapped here with the
required unsafe reasons; application code uses these checked wrappers.

> Intrinsics are an unsafe, target-specific boundary. Prefer safe
> capability wrappers (`std.fs`, `std.net`, `std.proc`, ...) in application code.

### Functions

- `pub fn m_alloc(size: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_free(ptr: i64, size: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_open(path: i64, flags: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_close(fd: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_size(fd: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_mmap(fd: i64, offset: i64, length: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_munmap(addr: i64, length: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_pread(fd: i64, buf: i64, count: i64, offset: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_pwrite(fd: i64, buf: i64, count: i64, offset: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_write(fd: i64, buf: i64, count: i64) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_exit(code: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_u8(addr: usize) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_u16(addr: usize) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_u32(addr: usize) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_i64(addr: usize) -> i64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_store_u8(addr: usize, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_store_u32(addr: usize, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_store_i64(addr: usize, value: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_f32(base: i64, index: i64) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_load_bf16(base: i64, index: i64) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_store_f32(base: i64, index: i64, value: f64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_fill_f32(base: i64, value: f64, count: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_dot_f32(left: i64, right: i64, count: i64) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_f32_from_bits(bits: i64) -> f32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_f32_bits(value: f32) -> u32` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_dequant(typ: i64, src: i64, dst: i64, count: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_sqrt(x: f64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_exp(x: f64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_sigmoid(x: f64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_silu(x: f64) -> f64` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_sigmoid_vec(dst: i64, src: i64, count: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_silu_vec(dst: i64, src: i64, count: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn m_lin2(dst: i64, src1: i64, src2: i64, w1: f64, w2: f64, count: i64)` — Declared inside a `foreign "intrinsic"` block; call only inside `unsafe` after validating its contract.
- `pub fn alloc(size: i64) -> i64`
- `pub fn free(ptr: i64, size: i64)`
- `pub fn open(path: i64, flags: i64) -> i64`
- `pub fn close(fd: i64)`
- `pub fn size(fd: i64) -> i64`
- `pub fn mmap(fd: i64, offset: i64, length: i64) -> i64`
- `pub fn munmap(addr: i64, length: i64)`
- `pub fn pread(fd: i64, buf: i64, count: i64, offset: i64) -> i64`
- `pub fn pwrite(fd: i64, buf: i64, count: i64, offset: i64) -> i64`
- `pub fn write(fd: i64, buf: i64, count: i64) -> i64`
- `pub fn exit(code: i64)`
- `pub fn load_u8(addr: usize) -> i64`
- `pub fn load_u16(addr: usize) -> i64`
- `pub fn load_u32(addr: usize) -> i64`
- `pub fn load_i64(addr: usize) -> i64`
- `pub fn store_u8(addr: usize, value: i64)`
- `pub fn store_u32(addr: usize, value: i64)`
- `pub fn store_i64(addr: usize, value: i64)`
- `pub fn load_f32(base: i64, index: i64) -> f32`
- `pub fn load_bf16(base: i64, index: i64) -> f32`
- `pub fn store_f32(base: i64, index: i64, value: f64)`
- `pub fn fill_f32(base: i64, value: f64, count: i64)`
- `pub fn dot_f32(left: i64, right: i64, count: i64) -> f32`
- `pub fn f32_from_bits(bits: i64) -> f32`
- `pub fn f32_bits(value: f32) -> u32`
- `pub fn dequant(typ: i64, src: i64, dst: i64, count: i64)`
- `pub fn sqrt(x: f64) -> f64`
- `pub fn exp(x: f64) -> f64`
- `pub fn sigmoid(x: f64) -> f64`
- `pub fn silu(x: f64) -> f64`
- `pub fn sigmoid_vec(dst: i64, src: i64, count: i64)`
- `pub fn silu_vec(dst: i64, src: i64, count: i64)`
- `pub fn lin2(dst: i64, src1: i64, src2: i64, w1: f64, w2: f64, count: i64)`

## `std.simd`

Source: `stdlib/src/std/simd.ceru`

Portable scalar reference implementations of the SIMD library contract.
Target backends may replace these with vector intrinsics when they preserve
the same scalar IEEE-754 semantics and reduction order.

### Functions

- `pub fn sum_f32(xs: [f32]) -> f32`
- `pub fn sum_f64(xs: [f64]) -> f64`
- `pub fn dot_f32(left: [f32], right: [f32]) -> f32`
- `pub fn dot_f64(left: [f64], right: [f64]) -> f64`
- `pub fn add_f32(left: [f32], right: [f32]) -> List[f32]`
- `pub fn add_f64(left: [f64], right: [f64]) -> List[f64]`
- `pub fn mul_f32(left: [f32], right: [f32]) -> List[f32]`
- `pub fn mul_f64(left: [f64], right: [f64]) -> List[f64]`
- `pub fn scale_f32(xs: [f32], factor: f32) -> List[f32]`
- `pub fn scale_f64(xs: [f64], factor: f64) -> List[f64]`
- `pub fn max_f64(xs: [f64]) -> Option[f64]`
- `pub fn min_f64(xs: [f64]) -> Option[f64]`

## `std.sort`

Source: `stdlib/src/std/sort.ceru`

Insertion sort and binary search helpers for common element types.

### Functions

- `pub fn sort_i64(values: inout List[i64])`
- `pub fn sort_i32(values: inout List[i32])`
- `pub fn sort_text(values: inout List[Text])`
- `pub fn binary_search_i64(values: [i64], needle: i64) -> usize`
- `pub fn is_sorted_i64(values: [i64]) -> bool`

## `std.sys`

Source: `stdlib/src/std/sys.ceru`

Capability-aware wrappers for low-level system services.  No ambient OS
authority exists; each function requires the explicit capability value.

### Functions

- `pub fn args_values(args: Args) -> [Text]`
- `pub fn env_get(env: Env, key: Text) -> Option[Text]`
- `pub fn env_scope(env: Env, keys: [Text]) -> Env`
- `pub fn fs_read_text(fs: Fs, path: Text) -> Result[Text, IoError]`
- `pub fn fs_write_text(fs: Fs, path: Text, value: Text) -> Result[(), IoError]`
- `pub fn fs_scope(fs: Fs, root: Text) -> Result[Fs, IoError]`
- `pub fn clock_now(clock: Clock) -> Instant`
- `pub fn clock_sleep(clock: Clock, duration: Duration)`
- `pub fn random_u64(rng: Rng) -> u64`
- `pub fn random_fill(rng: Rng, bytes: inout [u8])`
- `pub fn stdin_line(stdin: Stdin) -> Result[Text, IoError]`
- `pub fn stdin_all(stdin: Stdin) -> Result[Bytes, IoError]`
- `pub fn net_scope(net: Net, host: Text, port: u16) -> Result[Net, NetError]`
- `pub fn proc_scope(proc: Proc, programs: [Text]) -> Proc`
- `pub fn proc_run(proc: Proc, program: Text, args: [Text]) -> Result[Output, ProcError]`

## `std.testing`

Source: `stdlib/src/std/testing.ceru`

Small assertion helpers used by tests.

### Functions

- `pub fn assert_true(value: bool, message: Text)`
- `pub fn assert_false(value: bool, message: Text)`
- `pub fn assert_eq_i64(actual: i64, expected: i64)`
- `pub fn assert_eq_text(actual: Text, expected: Text)`
- `pub fn assert_ne_i64(actual: i64, unexpected: i64)`

## `std.text`

Source: `stdlib/src/std/text.ceru`

Text joining, trimming, splitting, padding, and integer parsing.

### Functions

- `pub fn join(parts: [Text], separator: Text) -> Text`
- `pub fn concat(parts: [Text]) -> Text`
- `pub fn join_list(parts: List[Text], separator: Text) -> Text`
- `pub fn repeat(value: Text, count: usize) -> Text`
- `pub fn lines(value: Text) -> List[Text]`
- `pub fn words(value: Text) -> List[Text]`
- `pub fn replace(value: Text, needle: Text, replacement: Text) -> Text`
- `pub fn split_lines(value: Text) -> List[Text]`
- `pub fn is_blank(value: Text) -> bool`
- `pub fn trim_start(value: Text) -> Text`
- `pub fn trim_end(value: Text) -> Text`
- `pub fn trim(value: Text) -> Text`
- `pub fn parse_i64(value: Text) -> Result[i64, ParseError]`
- `pub fn parse_u64(value: Text) -> Result[u64, ParseError]`
- `pub fn pad_left(value: Text, width: usize, fill: Text) -> Text`
- `pub fn pad_right(value: Text, width: usize, fill: Text) -> Text`
- `pub fn prefix(value: Text, count: usize) -> Text`
- `pub fn suffix_from(value: Text, start: usize) -> Text`

## `std.time`

Source: `stdlib/src/std/time.ceru`

Duration constructors and clock helpers over `Clock`.

### Functions

- `pub fn nanos(value: u64) -> Duration`
- `pub fn micros(value: u64) -> Duration`
- `pub fn millis(value: u64) -> Duration`
- `pub fn seconds(value: u64) -> Duration`
- `pub fn minutes(value: u64) -> Duration`
- `pub fn now(clock: Clock) -> Instant`
- `pub fn sleep(clock: Clock, duration: Duration)`
- `pub fn elapsed(start: Instant, end: Instant) -> Duration`
