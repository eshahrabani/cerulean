# Cerulean Command Center

A pure Cerulean dashboard application rendered by a software canvas. It has no
external toolkit, codec, or native binding dependencies: application state,
layout, drawing commands, and indexed-PNG export are Cerulean code.

The dashboard includes:

- five rendered workspaces: Dashboard, Agents, Builds, Packages, Settings;
- deterministic demo data with simulated metric cards, a sampled
  build-throughput chart, agent fleet progress, and an event stream (not real
  telemetry);
- build and package tables with selection and detail surfaces;
- a command palette, help overlay, theme switching, and pure input handlers;
- a headless self-test and deterministic screenshot output.

The key and click handlers live in `src/app.ceru` for host integration. The CLI
`main` currently has no live input loop: it renders frames, exports
screenshots, or runs the self-test and exits.

## Build and run

From the repository root:

```bash
./ceru build examples/gui_studio --out build/gui-studio
./build/gui-studio --self-test
./build/gui-studio --frames 1 --screenshot build/gui-studio.png
```

On x86-64 Linux the default build emits a self-contained static ELF with direct
Linux syscalls and no C runtime or linker participation.

Source layout:

- `src/gui_canvas.ceru` — pure Cerulean raster canvas and indexed-PNG writer;
- `src/model.ceru` — application state, demo data, simulation, theme tokens;
- `src/app.ceru` — layout, drawing commands, hit testing, keyboard handling;
- `src/main.ceru` — CLI flags, frame loop, screenshot export.
