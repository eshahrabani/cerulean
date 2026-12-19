# Cerulean VLC

A pure Cerulean media cockpit with a native Wayland desktop window. The app
implements the library and playlist model, transport controls, seeking, volume
policy, fixture header validation, viewport-scaled drawing, and self-tests
without external toolkits, codec libraries, C runtime, or native bindings. The
application paints through `std.gui`, which speaks the Wayland wire protocol
directly over a local Unix socket and presents shared-memory buffers;
`vlc_main` runs the live window and input loop. Headless screenshot and
self-test modes remain available. There is no full audio/video decoding.

## Build and run

```bash
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
./build/vlc_cerulean --fixtures tests/fixtures/media
```

The default command opens a resizable 1280×800 Wayland window using
`WAYLAND_DISPLAY` (default `wayland-0`) and `XDG_RUNTIME_DIR`. The window has a
client-side titlebar with minimize, maximize/restore, and close controls;
dragging the titlebar moves the window and edges resize it. The interface uses
a 1280×800 logical viewport that scales uniformly to larger windows and
fullscreen while preserving its 16:10 layout; 1280×800 is the minimum content
size, and input coordinates are mapped back into the logical viewport. Text is
rendered through `std.gui` with a common system TrueType font (DejaVu Sans
first, then Liberation Sans, Lato, Ubuntu, FreeSans, Noto Sans, or Arial),
falling back to the built-in bitmap font if none is available. It prints a
message and exits if the Wayland display cannot be opened. The default build
emits a self-contained static x86-64 ELF with direct Linux syscalls and no C
runtime or linker participation.

Headless rendering and tests require no display:

```bash
./build/vlc_cerulean --headless --fixtures tests/fixtures/media \
  --screenshot /tmp/vlc.png
./build/vlc_cerulean --frames 4 --fixtures tests/fixtures/media
./build/vlc_cerulean --self-test --fixtures tests/fixtures/media \
  --screenshot /tmp/vlc.png
```

`--screenshot PATH`, `--frames N`, or `--headless` selects headless rendering.
The self-test selects playlist tracks, validates basic container magic
(RIFF/WAVE, `OggS`, `ftyp`) and WAV duration, exercises play/pause/stop/seek
and volume bounds, models a software preview frame, and writes a 1280×800 PNG.
It does not validate codecs or decoded frames. See
[`tests/fixtures/media/README.md`](../../tests/fixtures/media/README.md) for
fixture details.

## Controls

Click the sidebar navigation rows to switch panels, click the transport
buttons or playlist rows, click `next media`, and drag the seek or volume bars.
The window accepts live keyboard and mouse input:

| Key | Action |
|---|---|
| Space | play/pause |
| `n` / `p` | next / previous track |
| `s` | stop |
| Left / Right | seek -5 s / +5 s |
| Up / Down | volume |
| `f` | toggle fullscreen |
| `q` / Escape | close |

The `f` key toggles the Wayland fullscreen state; the compositor delivers the
new size through an xdg-shell configure event, the interface rescales to it,
and the client-side titlebar hides while fullscreen. Closing the window
through the titlebar close button or the compositor also exits cleanly. The
self-test also simulates clicks on the sidebar, transport buttons, playlist
rows, seek bar, and volume bar to check hitbox alignment.

## Platform

The native window is Wayland, implemented in `std.gui` as a pure Cerulean
wire-protocol client over `Net` and `Env`. It uses the `std.platform` host
memory, descriptor-passing, shared-memory, and sleep wrappers for xdg-shell
windows, wl_shm buffers, pointer/keyboard input, client-side decorations,
HiDPI buffer scale, a software cursor, and antialiased TrueType text. No
platform libraries or toolkits are required beyond Linux x86-64 syscalls used
by the Cerulean machine runtime. `vlc_model` owns playlist/playback state,
`vlc_app` draws the interface through `std.gui` handles, `vlc_canvas` is a thin
facade over `std.gui`, and `vlc_main` drives the live event loop.
