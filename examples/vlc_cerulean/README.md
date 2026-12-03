# Cerulean VLC

A native GTK4 media cockpit written in Cerulean. The app implements the
library and playlist model, transport controls, seeking, volume policy,
drawing, keyboard/mouse handling, and self-tests in Cerulean. `std.media`
owns the libvlc codec bridge and exposes decoded frames as locked RGBA data.

## Build

```bash
./ceru build examples/vlc_cerulean --out build/vlc_cerulean
build/vlc_cerulean --fixtures tests/fixtures/media
```

The portable C backend is also supported:

```bash
./ceru build examples/vlc_cerulean --backend c --out build/vlc_cerulean-c
```

## Test

```bash
build/vlc_cerulean --self-test --fixtures tests/fixtures/media \
  --screenshot /tmp/vlc.png
```

The self-test loads the checked-in WAV, OGG, and MP4 fixtures, exercises
play/pause/stop/seek/volume/playlist paths, waits for a decoded video frame,
and writes a 1280×800 PNG. It works without a display by using the headless
GUI surface.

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

GTK4, Cairo, and the libvlc codec engine are host prerequisites. The media
fixtures are deterministic and checked in under `tests/fixtures/media/`.
