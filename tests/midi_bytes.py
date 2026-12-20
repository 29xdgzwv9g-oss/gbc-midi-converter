"""Build tiny Standard MIDI files for tests. No third-party MIDI library."""
from __future__ import annotations


def vlq(value):
    bytes_out = [value & 0x7F]
    value >>= 7
    while value:
        bytes_out.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(bytes_out))


def track_chunk(events):
    body = bytearray()
    for delta, payload in events:
        body.extend(vlq(delta))
        body.extend(payload)
    body.extend(vlq(0))
    body.extend(b"\xFF\x2F\x00")
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def midi_file(tracks, fmt=1, division=96):
    header = b"MThd" + (6).to_bytes(4, "big")
    header += fmt.to_bytes(2, "big")
    header += len(tracks).to_bytes(2, "big")
    header += division.to_bytes(2, "big")
    return header + b"".join(tracks)


def note_on(channel, pitch, vel=96):
    return bytes([0x90 | channel, pitch, vel])


def note_off(channel, pitch):
    return bytes([0x80 | channel, pitch, 0])


def simple_melody():
    """Two tracks: a high melody and a low bass, plus one drum hit."""
    tempo = track_chunk([
        (0, b"\xFF\x51\x03\x07\xA1\x20"),  # 120 BPM
        (0, b"\xFF\x58\x04\x04\x02\x18\x08"),
    ])
    lead = track_chunk([
        (0, note_on(0, 72)),
        (96, note_off(0, 72)),
        (0, note_on(0, 76)),
        (96, note_off(0, 76)),
        (0, note_on(0, 79)),
        (96, note_off(0, 79)),
        (0, note_on(9, 36, 100)),  # GM kick, should be dropped
        (24, note_off(9, 36)),
    ])
    bass = track_chunk([
        (0, note_on(1, 48)),
        (144, note_off(1, 48)),
        (0, note_on(1, 43)),
        (144, note_off(1, 43)),
    ])
    return midi_file([tempo, lead, bass], fmt=1, division=96)


def chord_and_extremes():
    """A C-major chord plus notes outside C2-B7, so folding and dropping show up."""
    events = [
        (0, b"\xFF\x51\x03\x07\xA1\x20"),
        (0, note_on(0, 24)),   # C1, folds up
        (0, note_on(0, 60)),
        (0, note_on(0, 64)),
        (0, note_on(0, 67)),
        (0, note_on(0, 112)),  # above B7, folds down
        (96, note_off(0, 24)),
        (0, note_off(0, 60)),
        (0, note_off(0, 64)),
        (0, note_off(0, 67)),
        (0, note_off(0, 112)),
    ]
    return midi_file([track_chunk(events)], fmt=0, division=96)
