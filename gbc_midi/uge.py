"""Write a hUGETracker .uge version 6 file."""
from __future__ import annotations

import struct
from pathlib import Path

from .timing import NO_NOTE, WAVE_BYTES
from .tracker import CHANNELS


def _u32(n):
    return struct.pack("<I", int(n) & 0xFFFFFFFF)


def _shortstring(text):
    raw = text.encode("latin-1", "replace")[:255]
    return bytes([len(raw)]) + raw + bytes(255 - len(raw))


def _empty_subpattern():
    rows = []
    for _ in range(64):
        rows.append(_u32(NO_NOTE) + _u32(0) + _u32(0) + _u32(0) + bytes([0]))
    return b"".join(rows)


def _duty_instrument(name, duty, volume=15):
    # duty: 0=12.5%, 1=25%, 2=50%, 3=75%
    parts = [
        _u32(0),
        _shortstring(name),
        _u32(0),  # length
        bytes([0]),  # length enabled
        bytes([volume]),
        _u32(1),  # volume sweep down
        bytes([0]),  # sweep change 0 = sustain
        _u32(0),  # freq sweep time
        _u32(0),  # sweep disabled
        _u32(0),  # sweep shift
        bytes([duty]),
        _u32(0),
        _u32(0),
        _u32(0),
        bytes([0]),  # subpattern disabled
        _empty_subpattern(),
    ]
    return b"".join(parts)


def _wave_instrument(name, volume=1, wave_index=0):
    # volume 1 = 100%
    parts = [
        _u32(1),
        _shortstring(name),
        _u32(0),
        bytes([0]),
        bytes([0]),
        _u32(0),
        bytes([0]),
        _u32(0),
        _u32(0),
        _u32(0),
        bytes([0]),
        _u32(volume),
        _u32(wave_index),
        _u32(0),
        bytes([0]),
        _empty_subpattern(),
    ]
    return b"".join(parts)


def _noise_instrument(name, volume, mode):
    parts = [
        _u32(2),
        _shortstring(name),
        _u32(1),
        bytes([1]),  # short length so hits decay
        bytes([volume]),
        _u32(1),
        bytes([3]),
        _u32(0),
        _u32(0),
        _u32(0),
        bytes([0]),
        _u32(0),
        _u32(0),
        _u32(mode),  # 0 = 15-bit, 1 = 7-bit
        bytes([0]),
        _empty_subpattern(),
    ]
    return b"".join(parts)


def _waves():
    nibbles = []
    for b in WAVE_BYTES:
        nibbles.append((b >> 4) & 0xF)
        nibbles.append(b & 0xF)
    first = bytes(nibbles)
    empty = bytes(32)
    return first + empty * 15


def _pattern_bytes(index, rows):
    out = [_u32(index)]
    for cell in rows:
        out.append(_u32(cell.note))
        out.append(_u32(cell.instrument))
        out.append(_u32(0))
        out.append(_u32(cell.effect))
        out.append(bytes([cell.param & 0xFF]))
    return b"".join(out)


def write_uge(path, song, title, comment=""):
    path = Path(path)
    parts = [
        _u32(6),
        _shortstring(title[:255]),
        _shortstring("gbc-midi-converter"),
        _shortstring(comment[:255] or "Converted from MIDI"),
    ]

    duty_defs = [("Lead 50%", 2)] + [("Harmony 25%", 1)] + [("Duty %d" % i, 2) for i in range(3, 16)]
    for name, duty in duty_defs:
        parts.append(_duty_instrument(name, duty))
    parts.append(_wave_instrument("Wave bass", 1, 0))
    for i in range(2, 16):
        parts.append(_wave_instrument("Wave %d" % i, 1, 0))
    parts.append(_noise_instrument("Noise tick", 10, 0))
    parts.append(_noise_instrument("Noise snare", 12, 1))
    parts.append(_noise_instrument("Noise kick", 14, 0))
    for i in range(4, 16):
        parts.append(_noise_instrument("Noise %d" % i, 8, 0))

    parts.append(_waves())
    parts.append(_u32(song["ticks_per_row"]))
    parts.append(bytes([0]))  # timer-based tempo off
    parts.append(_u32(0))  # timer divider
    parts.append(_u32(len(song["patterns"])))
    for i, pattern in enumerate(song["patterns"]):
        parts.append(_pattern_bytes(i, pattern))

    for name in CHANNELS:
        order = song["orders"][name]
        parts.append(_u32(len(order) + 1))  # documented off-by-one
        for index in order:
            parts.append(_u32(index))
            parts.append(_u32(0))

    empty_routine = _u32(1) + b"\x00"
    for _ in range(16):
        parts.append(empty_routine)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(parts))
    return path


def read_uge_header(path):
    data = Path(path).read_bytes()
    version = struct.unpack_from("<I", data, 0)[0]
    name_len = data[4]
    name = data[5:5 + name_len].decode("latin-1")
    return version, name, len(data)
