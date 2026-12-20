"""Quantize a frame-grid arrangement onto hUGETracker rows and patterns."""
from __future__ import annotations

import math

from .midi import MidiError
from .timing import (
    MAX_ORDERS,
    NO_NOTE,
    PATTERN_ROWS,
    VBLANK_HZ,
    huge_note,
)

# Effect codes as stored in .uge (high nibble of the tracker effect).
FX_NONE = 0
FX_JUMP = 0xB
FX_BREAK = 0xD
FX_CUT = 0xE

CHANNELS = ("pulse1", "pulse2", "wave", "noise")
PITCHED = ("pulse1", "pulse2", "wave")

# Noise hit -> (instrument 1..15, hUGE note 0..71)
NOISE_MAP = {
    1: (1, 48),  # tick
    2: (2, 40),  # snare, 7-bit instrument
    3: (3, 32),  # kick
}


class Cell:
    __slots__ = ("note", "instrument", "effect", "param")

    def __init__(self, note=NO_NOTE, instrument=0, effect=0, param=0):
        self.note = note
        self.instrument = instrument
        self.effect = effect
        self.param = param

    def key(self):
        return (self.note, self.instrument, self.effect, self.param)

    def copy(self):
        return Cell(self.note, self.instrument, self.effect, self.param)


def choose_ticks_per_row(frames, bpm):
    """Pick a row length that keeps timing usable and the order list legal."""
    thirtysecond = VBLANK_HZ * 7.5 / max(float(bpm), 1.0)
    tpr = int(round(thirtysecond))
    tpr = max(2, min(12, tpr))
    while True:
        rows = (frames + tpr - 1) // tpr + 1  # music rows plus a jump row
        orders = (rows + PATTERN_ROWS - 1) // PATTERN_ROWS
        if orders <= MAX_ORDERS - 1:
            return tpr
        tpr += 1
        if tpr > 255:
            raise MidiError("song is too long for hUGEDriver's 127-order limit")


def _majority(values):
    counts = {}
    for value in values:
        if value:
            counts[value] = counts.get(value, 0) + 1
    if not counts:
        return 0
    return max(counts, key=lambda p: (counts[p], p))


def quantize(arrangement, ticks_per_row):
    frames = arrangement["frames"]
    nrows = max(1, (frames + ticks_per_row - 1) // ticks_per_row)
    grids = arrangement["grids"]
    onsets = arrangement["onsets"]
    pitched_rows = {name: [] for name in PITCHED}
    noise_rows = []

    for row in range(nrows):
        start = row * ticks_per_row
        end = min(frames, start + ticks_per_row)
        for name in PITCHED:
            grid = grids[name]
            onset = onsets[name]
            window = grid[start:end]
            pitch = 0
            retrigger = False
            onset_pitch = 0
            for f in range(start, end):
                if onset[f] and grid[f]:
                    onset_pitch = grid[f]
            if onset_pitch:
                pitch = onset_pitch
                retrigger = True
            else:
                pitch = _majority(window)
            pitched_rows[name].append((pitch, retrigger))

        hit = 0
        for f in range(start, end):
            kind = grids["noise"][f]
            if kind:
                hit = kind
                break
        noise_rows.append(hit)

    return {
        "ticks_per_row": ticks_per_row,
        "rows": nrows,
        "pitched": pitched_rows,
        "noise": noise_rows,
    }


def _pitched_cells(row_notes, instrument):
    cells = []
    prev = 0
    for pitch, retrigger in row_notes:
        cell = Cell()
        if pitch and (pitch != prev or retrigger):
            cell.note = huge_note(pitch)
            cell.instrument = instrument
        elif pitch == 0 and prev:
            cell.effect = FX_CUT
            cell.param = 1
        cells.append(cell)
        prev = pitch
    if prev:
        cells.append(Cell(effect=FX_CUT, param=1))
    return cells


def _noise_cells(hits):
    cells = []
    prev = 0
    for kind in hits:
        cell = Cell()
        if kind:
            instr, note = NOISE_MAP[kind]
            cell.note = note
            cell.instrument = instr
        elif prev:
            cell.effect = FX_CUT
            cell.param = 1
        cells.append(cell)
        prev = kind
    if prev:
        cells.append(Cell(effect=FX_CUT, param=1))
    return cells


def _pad_pattern(cells):
    out = [c.copy() for c in cells]
    while len(out) < PATTERN_ROWS:
        out.append(Cell())
    return out[:PATTERN_ROWS]


def build_song(arrangement, loop=False):
    tpr = choose_ticks_per_row(arrangement["frames"], arrangement["bpm"])
    quantized = quantize(arrangement, tpr)
    voices = arrangement["voices"]

    streams = {
        "pulse1": _pitched_cells(quantized["pitched"]["pulse1"], 1),
        "pulse2": _pitched_cells(quantized["pitched"]["pulse2"], 2) if voices == 4 else [Cell() for _ in quantized["pitched"]["pulse2"]],
        "wave": _pitched_cells(quantized["pitched"]["wave"], 1),
        "noise": _noise_cells(quantized["noise"]) if voices == 4 else [Cell() for _ in quantized["noise"]],
    }
    music_rows = max(len(stream) for stream in streams.values())
    for name in CHANNELS:
        while len(streams[name]) < music_rows:
            streams[name].append(Cell())

    # One extra row carries the loop or stop jump so note cuts keep their slot.
    jump = Cell()
    if loop:
        jump.effect = FX_BREAK
        jump.param = 1  # D01 = start next order at row 0; last order wraps to 0
    streams["pulse1"].append(jump)
    for name in CHANNELS[1:]:
        streams[name].append(Cell())

    total_rows = music_rows + 1
    order_count = max(1, math.ceil(total_rows / PATTERN_ROWS))

    patterns = {name: [] for name in CHANNELS}
    for order in range(order_count):
        start = order * PATTERN_ROWS
        for name in CHANNELS:
            chunk = streams[name][start:start + PATTERN_ROWS]
            patterns[name].append(_pad_pattern(chunk))

    silent_order = None
    if not loop:
        silent_order = order_count
        # Bxx is 1-based. Jump to the silent order after the music.
        jump_index = music_rows
        jump_order = jump_index // PATTERN_ROWS
        jump_row = jump_index % PATTERN_ROWS
        patterns["pulse1"][jump_order][jump_row].effect = FX_JUMP
        patterns["pulse1"][jump_order][jump_row].param = silent_order + 1
        for name in CHANNELS:
            silent = _pad_pattern([])
            silent[PATTERN_ROWS - 1].effect = FX_JUMP
            silent[PATTERN_ROWS - 1].param = silent_order + 1
            patterns[name].append(silent)
        order_count += 1

    if order_count > MAX_ORDERS:
        raise MidiError("song needs %d orders; hUGEDriver allows %d" % (order_count, MAX_ORDERS))

    # Deduplicate identical patterns across channels. Orders stay per channel.
    unique = []
    index_of = {}
    orders = {name: [] for name in CHANNELS}
    for order in range(order_count):
        for name in CHANNELS:
            key = tuple(cell.key() for cell in patterns[name][order])
            if key not in index_of:
                index_of[key] = len(unique)
                unique.append(patterns[name][order])
            orders[name].append(index_of[key])

    return {
        "ticks_per_row": tpr,
        "loop": loop,
        "voices": voices,
        "music_rows": music_rows,
        "order_count": order_count,
        "patterns": unique,
        "orders": orders,
        "frames": arrangement["frames"],
        "seconds": arrangement["seconds"],
        "quantized_seconds": (music_rows * tpr) / VBLANK_HZ,
    }
