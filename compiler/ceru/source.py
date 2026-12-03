"""Source files, UTF-8 byte offsets, and span helpers.

Cerulean spans are UTF-8 byte offsets: start inclusive, end exclusive.
Python strings are indexed by code point, so every source keeps a
code-point <-> byte map.
"""

from __future__ import annotations

import bisect
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    file: str
    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid span {self.file}:{self.start}-{self.end}")

    def merge(self, other: "Span") -> "Span":
        return Span(self.file, min(self.start, other.start), max(self.end, other.end))


def posix(path: str) -> str:
    return path.replace(os.sep, "/")


class Source:
    """One UTF-8 source file. ``text`` may contain replacement characters."""

    __slots__ = (
        "path",
        "text",
        "data",
        "c2b",
        "line_starts",
        "decode_error",
    )

    def __init__(self, path: str, data: bytes | str):
        self.path = posix(path)
        self.decode_error: int | None = None
        if isinstance(data, str):
            self.text = data
            self.data = data.encode("utf-8")
        else:
            self.data = data
            try:
                self.text = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                self.decode_error = exc.start
                self.text = data.decode("utf-8", "replace")
        # c2b[i] is the byte offset of code point i; c2b[len] == len(data).
        c2b = [0] * (len(self.text) + 1)
        total = 0
        for i, ch in enumerate(self.text):
            c2b[i] = total
            total += len(ch.encode("utf-8"))
        c2b[len(self.text)] = total
        self.c2b = c2b
        starts = [0]
        byte = 0
        for ch in self.text:
            byte += len(ch.encode("utf-8"))
            if ch == "\n":
                starts.append(byte)
        self.line_starts = starts

    def byte_of_char(self, index: int) -> int:
        return self.c2b[index]

    def char_of_byte(self, offset: int) -> int:
        return bisect.bisect_right(self.c2b, offset) - 1

    def line_col(self, offset: int) -> tuple[int, int]:
        line = bisect.bisect_right(self.line_starts, offset) - 1
        return line + 1, offset - self.line_starts[line] + 1

    def slice_bytes(self, start: int, end: int) -> str:
        return self.data[start:end].decode("utf-8", "replace")

    def slice_chars(self, cstart: int, cend: int) -> str:
        return self.text[cstart:cend]


class SourceMap:
    def __init__(self) -> None:
        self.sources: dict[str, Source] = {}

    def add(self, source: Source) -> Source:
        self.sources[source.path] = source
        return source

    def get(self, path: str) -> Source | None:
        return self.sources.get(posix(path))

    def line_col(self, path: str, offset: int) -> tuple[int | None, int | None]:
        src = self.get(path)
        if src is None:
            return None, None
        return src.line_col(offset)
