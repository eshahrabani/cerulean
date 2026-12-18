# Media fixtures

Deterministic, tiny fixtures used by
`legacy/compiler/tests/test_vlc_app.py` and by `examples/vlc_cerulean`
(`--self-test --fixtures tests/fixtures/media`):

- `tone.wav` — 2 s mono PCM sine (WAV duration is checked by the tests);
- `tone.ogg` — intended 2 s mono Vorbis sine;
- `clip.mp4` — intended 2 s 160×90 H.264 video plus AAC audio.

The listed formats and durations beyond WAV duration are intended/specification
properties, not all verified by the current tests: the existing checks only
validate basic container magic and WAV duration. The `examples/vlc_cerulean`
self-test uses these headers plus playback state and a software preview
screenshot (PNG) without host codec installation. Full audio/video decoding
remains a Level 7 target; see
[`spec/CONFORMANCE.md`](../../../spec/CONFORMANCE.md).
