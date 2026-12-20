"""Standard MIDI file reader.

Format 0 and 1, tick-based division. Note on/off, tempo, and time signature
are kept. Program change, velocity on pitched voices, pitch bend, and
controllers are ignored. Channel 10 percussion is counted and dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class MidiError(ValueError):
    pass


@dataclass
class MidiNote:
    start: int
    end: int
    pitch: int
    velocity: int
    track: int
    channel: int


@dataclass
class MidiSong:
    division: int
    tempos: list  # (tick, microseconds per quarter), sorted, tick 0 present
    timesigs: list  # (tick, numerator, denominator)
    notes: list  # MidiNote, pitched notes only
    parts: dict  # (track, channel) -> list of (start, end, pitch)
    track_end: int
    percussion_dropped: int = 0
    track_names: dict = field(default_factory=dict)


def read_vlq(data, i):
    n = 0
    for _ in range(4):
        if i >= len(data):
            raise MidiError("truncated variable-length value")
        b = data[i]
        i += 1
        n = (n << 7) | (b & 0x7F)
        if b < 0x80:
            return n, i
    raise MidiError("variable-length value longer than 4 bytes")


def parse_midi(data):
    if data[:4] != b"MThd" or len(data) < 14:
        raise MidiError("not a Standard MIDI file")
    header_len = int.from_bytes(data[4:8], "big")
    if header_len < 6:
        raise MidiError("bad MIDI header length")
    fmt = int.from_bytes(data[8:10], "big")
    ntrks = int.from_bytes(data[10:12], "big")
    division = int.from_bytes(data[12:14], "big")
    if fmt not in (0, 1):
        raise MidiError("only MIDI format 0 and 1 are supported")
    if division & 0x8000:
        raise MidiError("SMPTE time division is not supported")
    if division == 0:
        raise MidiError("MIDI division is zero")

    i = 8 + header_len
    tempos = []
    timesigs = []
    notes = []
    parts = {}
    track_names = {}
    track_end = 0
    percussion_dropped = 0

    for track in range(ntrks):
        if i + 8 > len(data) or data[i:i + 4] != b"MTrk":
            raise MidiError("missing MTrk chunk")
        length = int.from_bytes(data[i + 4:i + 8], "big")
        i += 8
        end = i + length
        if end > len(data):
            raise MidiError("truncated MIDI track")
        tick = 0
        running = None
        sounding = {}  # (channel, pitch) -> [(start, velocity)]
        while i < end:
            delta, i = read_vlq(data, i)
            tick += delta
            if i >= end:
                raise MidiError("truncated MIDI event")
            status = data[i]
            if status == 0xFF:
                i += 1
                if i >= end:
                    raise MidiError("truncated meta event")
                meta = data[i]
                i += 1
                ln, i = read_vlq(data, i)
                payload = data[i:i + ln]
                i += ln
                running = None
                if meta == 0x51 and ln == 3:
                    tempos.append((tick, int.from_bytes(payload, "big")))
                elif meta == 0x58 and ln >= 2:
                    timesigs.append((tick, payload[0], 1 << payload[1]))
                elif meta == 0x03:
                    try:
                        track_names[track] = payload.decode("latin-1")
                    except Exception:
                        pass
                continue
            if status in (0xF0, 0xF7):
                i += 1
                ln, i = read_vlq(data, i)
                i += ln
                running = None
                continue
            if status & 0x80:
                running = status
                i += 1
            elif running is None:
                raise MidiError("MIDI running status used before a status byte")
            else:
                status = running
            kind = status & 0xF0
            channel = status & 0x0F
            if kind in (0xC0, 0xD0):
                i += 1
                continue
            if i + 1 >= end:
                raise MidiError("truncated MIDI channel event")
            p1 = data[i]
            p2 = data[i + 1]
            i += 2
            if channel == 9:
                if kind == 0x90 and p2:
                    percussion_dropped += 1
                continue
            key = (channel, p1)
            if kind == 0x90 and p2:
                sounding.setdefault(key, []).append((tick, p2))
            elif kind == 0x80 or (kind == 0x90 and p2 == 0):
                starts = sounding.get(key)
                if starts:
                    start, vel = starts.pop(0)
                    if tick > start:
                        notes.append(MidiNote(start, tick, p1, vel, track, channel))
                        parts.setdefault((track, channel), []).append((start, tick, p1))
                    if not starts:
                        del sounding[key]
        for (channel, pitch), starts in sounding.items():
            for start, vel in starts:
                if tick > start:
                    notes.append(MidiNote(start, tick, pitch, vel, track, channel))
                    parts.setdefault((track, channel), []).append((start, tick, pitch))
        track_end = max(track_end, tick)
        i = end

    notes = [n for n in notes if n.end > n.start]
    parts = {k: v for k, v in parts.items() if v}
    if not notes:
        raise MidiError("MIDI file has no playable notes")
    tempos.sort()
    if not tempos or tempos[0][0] != 0:
        tempos.insert(0, (0, 500000))
    timesigs.sort()
    if not timesigs or timesigs[0][0] != 0:
        timesigs.insert(0, (0, 4, 4))
    return MidiSong(
        division=division,
        tempos=tempos,
        timesigs=timesigs,
        notes=notes,
        parts=parts,
        track_end=track_end,
        percussion_dropped=percussion_dropped,
        track_names=track_names,
    )


def tick_to_seconds(tick, tempos, division):
    seconds = 0.0
    prev_tick = 0
    uspq = tempos[0][1]
    for t, tempo in tempos:
        if t >= tick:
            break
        seconds += (t - prev_tick) * uspq / (division * 1_000_000)
        prev_tick = t
        uspq = tempo
    seconds += (tick - prev_tick) * uspq / (division * 1_000_000)
    return seconds
