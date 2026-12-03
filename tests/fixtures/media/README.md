# Media fixtures

Deterministic, tiny fixtures used by `test_vlc_app.py` and
`examples/vlc_cerulean --self-test`:

- `tone.wav` — 2 s mono PCM sine;
- `tone.ogg` — 2 s mono Vorbis sine;
- `clip.mp4` — 2 s 160×90 H.264 video plus AAC audio.

They are small enough to review and decode with libvlc in both LLVM and C
backend builds.
