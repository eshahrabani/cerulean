# Cerulean VLC

A pure Cerulean media cockpit written entirely in Cerulean. The app implements
the library and playlist model, transport controls, seeking, volume policy,
fixture header validation, drawing, and self-tests without external toolkits,
codec libraries, or native bindings. The checked-in `vlc_canvas` module renders
the interface in software and writes indexed PNG screenshots directly from
Cerulean. The CLI renders frames or screenshots and runs self-tests; it does not
accept live input. There is no full audio/video decoding.

## Build and run

```bash
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
./build/vlc_cerulean --fixtures tests/fixtures/media
```

The default build emits a self-contained static x86-64 ELF with direct Linux
syscalls and no C runtime or linker participation.

## Test

```bash
./build/vlc_cerulean --self-test --fixtures tests/fixtures/media \
  --screenshot /tmp/vlc.png
```

The self-test selects playlist tracks, validates basic container magic
(RIFF/WAVE, `OggS`, `ftyp`) and WAV duration, exercises play/pause/stop/seek
and volume bounds, models a software preview frame, and writes a 1280×800 PNG.
It works without a display or host codec installation; it does not validate
codecs or decoded frames. See
[`tests/fixtures/media/README.md`](../../tests/fixtures/media/README.md) for fixture
details.

## Keys

These are library key handlers in `vlc_app`; the CLI does not run a live input
loop.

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
Cerulean machine runtime.
