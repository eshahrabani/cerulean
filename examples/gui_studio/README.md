# Cerulean Command Center

A high-complexity native GTK4 desktop application written in Cerulean. It is
not a web shell or a mock: the application state, event handling, layout, and
drawing commands are Cerulean code; the native GTK4/Cairo boundary is exposed
by `std.gui`.

The dashboard includes:

- five interactive workspaces: Dashboard, Agents, Builds, Packages, Settings;
- live metric cards, a sampled build-throughput chart, agent fleet progress,
  and a scrolling event stream;
- build and package tables with selection and detail surfaces;
- a command palette, help overlay, theme switching, mouse and keyboard input,
  responsive canvas dimensions, and a Cairo-rendered frame queue;
- a headless self-test and optional PNG screenshot path for verification.

## Build and run

From the repository root:

```bash
./ceru build examples/gui_studio --out build/gui-studio
./build/gui-studio
```

Headless verification (no display required):

```bash
./build/gui-studio --self-test
```

Render the current frame to a PNG (requires a display for the GTK window, but
the offscreen Cairo renderer is deterministic):

```bash
./build/gui-studio --frames 1 --screenshot build/gui-studio.png
```

Keyboard controls: `1`–`5` switch workspaces, `T` toggles the theme, `K` opens
the command palette, `?` opens help, and `Q` quits. Mouse clicks select
sidebar entries, agents, builds, packages, and settings controls.

Source layout:

- `src/model.ceru` — application state, demo data, simulation, theme tokens;
- `src/app.ceru` — layout, drawing commands, hit testing, keyboard handling;
- `src/main.ceru` — CLI flags, window lifecycle, frame loop.
