# Cerulean VLC

A pure Cerulean media cockpit with a native X11 desktop window. The app
implements the library and playlist model, transport controls, seeking, volume
policy, fixture header validation, software drawing, and self-tests without
external toolkits, codec libraries, C runtime, or native bindings. The
checked-in `vlc_x11` module speaks the X11 wire protocol over a local Unix
socket, `vlc_canvas` renders the interface in software, and `vlc_main` runs the
live window loop. Headless screenshot and self-test modes remain available.
There is no full audio/video decoding.

## Build and run

```bash
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
./build/vlc_cerulean --fixtures tests/fixtures/media
```

The default command opens a resizable 1280×800 native window using `DISPLAY`
and the local X11/Xwayland socket `/tmp/.X11-unix/X<display>`, authenticating
from `XAUTHORITY` (or `~/.Xauthority`). It prints a message and exits if the
display cannot be opened. The default build emits a self-contained static
x86-64 ELF with direct Linux syscalls and no C runtime or linker participation.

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

Click the transport buttons or playlist rows, and drag the seek or volume bars.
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

Fullscreen requests are limited to displays with at most 4,000,000 pixels; on
larger displays the app reports that fullscreen is unavailable and stays
windowed. Closing the window through the window manager also exits cleanly.

## Platform

The native window is X11/Xwayland; it uses `std.platform` unsafe host-memory
and descriptor wrappers behind `vlc_x11` and connects through the `Net`
capability. No platform libraries or toolkits are required beyond Linux x86-64
syscalls used by the Cerulean machine runtime.
