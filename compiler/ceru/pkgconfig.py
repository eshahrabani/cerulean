"""Conservative pkg-config integration for native foreign modules."""

from __future__ import annotations

import shlex
import shutil
import subprocess

# Foreign link names are C library names. Map the ones that are normally
# consumed through pkg-config to their package names. Unknown names remain
# plain `-l<name>` flags.
_PACKAGES = {
    "gtk-4": "gtk4",
    "gtk4": "gtk4",
    "gdk-4": "gtk4",
    "cairo": "cairo",
    "cairo-gobject": "cairo-gobject",
    "gobject-2.0": "gobject-2.0",
    "glib-2.0": "glib-2.0",
    "gio-2.0": "gio-2.0",
    "pango": "pango",
    "pangocairo": "pangocairo",
    "sqlite3": "sqlite3",
    "libcurl": "libcurl",
    "openssl": "openssl",
    "zlib": "zlib",
    "sdl2": "sdl2",
    "glfw3": "glfw3",
}


def flags(libs: list[str]) -> tuple[list[str], list[str]]:
    """Return ``(cflags, libs)`` from pkg-config for known link names."""
    pkg_config = shutil.which("pkg-config")
    if not pkg_config:
        return [], []
    cflags: list[str] = []
    link: list[str] = []
    seen: set[str] = set()
    for lib in libs:
        package = _PACKAGES.get(lib.strip())
        if not package or package in seen:
            continue
        seen.add(package)
        ok = subprocess.run(
            [pkg_config, "--exists", package],
            capture_output=True,
            text=True,
        )
        if ok.returncode != 0:
            continue
        for flag, bucket in (("--cflags", cflags), ("--libs", link)):
            proc = subprocess.run(
                [pkg_config, flag, package], capture_output=True, text=True
            )
            if proc.returncode == 0:
                bucket.extend(shlex.split(proc.stdout.strip()))
    return cflags, link
