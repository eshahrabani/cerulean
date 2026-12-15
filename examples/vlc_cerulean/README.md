# Cerulean VLC

A pure Cerulean media cockpit written entirely in Cerulean. The app implements
the library and playlist model, transport controls, seeking, volume policy,
fixture header validation, drawing, input handling, and self-tests without
external toolkits, codec libraries, or native bindings. The checked-in
`vlc_canvas` module renders the interface in software and writes indexed PNG
screenshots directly from Cerulean.

## Build

```bash
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
build/vlc_cerulean --fixtures tests/fixtures/media
```

The default build emits a self-contained static x86-64 ELF with direct Linux
syscalls and no C runtime or linker participation.

## Test

```bash
./build/vlc_cerulean --self-test --fixtures tests/fixtures/media \
  --screenshot /tmp/vlc.png
```

The self-test loads the checked-in WAV, OGG, and MP4 fixtures, validates their
container headers in Cerulean, exercises play/pause/stop/seek/volume/playlist
paths, models a software preview frame, and writes a 1280×800 PNG. It works
without a display or host codec installation; audio/video decoding is not
implemented.

## Keys

| Key | Action |
|---|---|
| Space | play/pause |
| `n` / `p` | next / previous track |
| `s` | stop |
| Left / Right | seek -5 s / +5 s |
| Up / Down | volume |
| `f` | fullscreen state |
| `q` / Escape | close |

## Platform

No platform libraries are required beyond Linux x86-64 syscalls used by the
Cerulean machine runtime. The media fixtures are deterministic and checked in
under `tests/fixtures/media/`.
