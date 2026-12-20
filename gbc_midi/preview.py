"""Game Boy-like WAV preview. This is an approximation, not a hardware capture."""
from __future__ import annotations

import struct
import wave
from pathlib import Path

from .timing import NOTE_FREQ, NOISE_KICK, NOISE_SNARE, NOISE_TICK, VBLANK_HZ, WAVE_BYTES

SAMPLE_RATE = 44100


def wave_table():
    samples = []
    for b in WAVE_BYTES:
        samples.append(((b >> 4) & 0xF))
        samples.append(b & 0xF)
    return [((s - 7.5) / 7.5) for s in samples]


WAVE = wave_table()


def pulse_hz(freq_reg):
    return 131072.0 / (2048 - freq_reg)


def wave_hz(freq_reg):
    return 65536.0 / (2048 - freq_reg)


def frames_to_samples(frames):
    return max(1, int(round(frames * SAMPLE_RATE / VBLANK_HZ)))


def tile_cycle(cycle, n):
    if n <= 0:
        return []
    reps = n // len(cycle) + 1
    return (cycle * reps)[:n]


def collapse_grid(grid, onsets=None):
    events = []
    if not grid:
        return events
    pitch = grid[0]
    dur = 1
    start_on = bool(onsets and onsets[0] and pitch)
    for i, value in enumerate(grid[1:], start=1):
        retrigger = bool(onsets and onsets[i] and value == pitch and value != 0)
        if value == pitch and dur < 255 and not retrigger:
            dur += 1
        else:
            events.append((pitch, dur))
            pitch = value
            dur = 1
    events.append((pitch, dur))
    return events


def noise_events(grid):
    events = []
    i = 0
    total = len(grid)
    while i < total:
        kind = grid[i]
        if kind:
            dur = 3 if kind != NOISE_TICK else 2
            dur = min(dur, total - i)
            events.append((kind, dur))
            i += dur
        else:
            rest = 1
            i += 1
            while i < total and grid[i] == 0:
                rest += 1
                i += 1
            events.append((0, rest))
    return events or [(0, 1)]


def render_square(events, duty, amp):
    out = []
    for note, dur in events:
        n = frames_to_samples(dur)
        if not note:
            out.extend([0.0] * n)
            continue
        hz = pulse_hz(NOTE_FREQ[note - 1])
        period = max(2, int(round(SAMPLE_RATE / hz)))
        high = max(1, min(period - 1, int(round(period * duty))))
        cycle = [amp] * high + [-amp] * (period - high)
        out.extend(tile_cycle(cycle, n))
    return out


def render_wave(events, amp):
    out = []
    for note, dur in events:
        n = frames_to_samples(dur)
        if not note:
            out.extend([0.0] * n)
            continue
        hz = wave_hz(NOTE_FREQ[note - 1])
        step = hz * 32.0 / SAMPLE_RATE
        period = max(32, int(round(32.0 / step)))
        cycle = [WAVE[int(i * step) & 31] * amp for i in range(period)]
        out.extend(tile_cycle(cycle, n))
    return out


def render_noise(events, amp):
    out = []
    lfsr = 0x7FFF
    for kind, dur in events:
        n = frames_to_samples(dur)
        if not kind:
            out.extend([0.0] * n)
            continue
        period = {NOISE_TICK: 6, NOISE_SNARE: 10, NOISE_KICK: 18}[kind]
        width7 = kind == NOISE_SNARE
        env = amp * {NOISE_TICK: 0.55, NOISE_SNARE: 0.85, NOISE_KICK: 1.0}[kind]
        hold = 0
        sample = 1.0 if (lfsr & 1) == 0 else -1.0
        hit = []
        for i in range(n):
            if hold <= 0:
                bit = (lfsr ^ (lfsr >> 1)) & 1
                lfsr = (lfsr >> 1) | (bit << 14)
                if width7:
                    lfsr = (lfsr & ~0x40) | (bit << 6)
                sample = 1.0 if (lfsr & 1) == 0 else -1.0
                hold = period
            hold -= 1
            hit.append(sample * env * (1.0 - (i / n)))
        out.extend(hit)
    return out


def mix_preview(arrangement):
    grids = arrangement["grids"]
    onsets = arrangement["onsets"]
    ch1 = render_square(collapse_grid(grids["pulse1"], onsets["pulse1"]), 0.50, 0.46)
    ch2 = render_square(collapse_grid(grids["pulse2"], onsets["pulse2"]), 0.25, 0.30)
    ch3 = render_wave(collapse_grid(grids["wave"], onsets["wave"]), 0.40)
    ch4 = render_noise(noise_events(grids["noise"]), 0.22)
    n = max(len(ch1), len(ch2), len(ch3), len(ch4))
    mix = [0.0] * n
    for buf in (ch1, ch2, ch3, ch4):
        for i, sample in enumerate(buf):
            mix[i] += sample
    peak = max((abs(s) for s in mix), default=1.0) or 1.0
    scale = 0.89 / peak
    return [s * scale for s in mix]


def write_wav(path, samples):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray(len(samples) * 2)
    for i, sample in enumerate(samples):
        value = int(round(sample * 32767.0))
        if value > 32767:
            value = 32767
        elif value < -32767:
            value = -32767
        struct.pack_into("<h", pcm, i * 2, value)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
