"""Automatic Game Boy voice arrangement.

Four-voice mode paints the highest sounding pitch on pulse 1, the lowest on
wave, and a remaining inner pitch on pulse 2. Noise hits are invented from
chord onsets, bass downbeats, and strong velocities, because General MIDI
percussion is dropped.

Two-voice mode keeps pulse 1 and wave, and leaves pulse 2 and noise silent
so a game can use those channels for sound effects. Lead and bass follow
the track-aware split: lowest mean-pitch part as bass, highest as lead.
"""
from __future__ import annotations

from .midi import MidiError, tick_to_seconds
from .timing import (
    NOISE_KICK,
    NOISE_REST,
    NOISE_SNARE,
    NOISE_TICK,
    VBLANK_HZ,
    fold_pitch,
)


def mean_pitch(notes):
    return sum(p for _, _, p in notes) / len(notes)


def assign_two_voices(parts):
    """Pick a lead group and a bass group, then fold leftover parts by pitch."""
    ranked = sorted(parts.items(), key=lambda kv: mean_pitch(kv[1]))
    if len(ranked) == 1:
        notes = ranked[0][1]
        pitches = sorted(p for _, _, p in notes)
        split = pitches[len(pitches) // 2]
        bass = [n for n in notes if n[2] < split]
        lead = [n for n in notes if n[2] >= split]
        if not bass:
            bass = list(lead)
        if not lead:
            lead = list(bass)
        return lead, bass

    _bass_key, bass_notes = ranked[0]
    _lead_key, lead_notes = ranked[-1]
    lead = list(lead_notes)
    bass = list(bass_notes)
    split = (mean_pitch(lead_notes) + mean_pitch(bass_notes)) / 2
    for _key, notes in ranked[1:-1]:
        for note in notes:
            (lead if note[2] >= split else bass).append(note)
    return lead, bass


def _frame_span(start, end, tempos, division):
    sf = int(round(tick_to_seconds(start, tempos, division) * VBLANK_HZ))
    ef = int(round(tick_to_seconds(end, tempos, division) * VBLANK_HZ))
    if ef <= sf:
        ef = sf + 1
    return sf, ef


def _choose_harmony(candidates, prev):
    if not candidates:
        return 0
    if prev:
        return min(candidates, key=lambda p: (abs(p - prev), -p))
    return max(candidates)


def _meter_marks(song, total):
    timesigs = song.timesigs
    sig_i = 0
    numer, denom = timesigs[0][1], timesigs[0][2]
    beat_frames = set()
    bar_frames = set()
    tick = 0
    track_end = song.track_end
    division = song.division
    tempos = song.tempos
    while tick <= track_end:
        while sig_i + 1 < len(timesigs) and timesigs[sig_i + 1][0] <= tick:
            sig_i += 1
            numer, denom = timesigs[sig_i][1], timesigs[sig_i][2]
        frame = int(round(tick_to_seconds(tick, tempos, division) * VBLANK_HZ))
        if 0 <= frame < total:
            beat_frames.add(frame)
            beats_per_bar = numer if denom <= 4 else max(1, numer // 3)
            sig_tick = timesigs[sig_i][0]
            beat_ticks = max(1, int(round(division * 4 / denom)))
            if denom >= 8 and numer % 3 == 0:
                beat_ticks *= 3
                beats_per_bar = numer // 3
            rel = tick - sig_tick
            if rel % max(1, beat_ticks * beats_per_bar) == 0:
                bar_frames.add(frame)
        step = max(1, int(round(division * 4 / denom)))
        if denom >= 8 and numer % 3 == 0:
            step *= 3
        tick += step
    return beat_frames, bar_frames


def _noise_grid(total, onsets, bass_on, lead_on, velocities, beat_frames, bar_frames):
    vel_sorted = sorted(velocities)
    strong_vel = vel_sorted[int(len(vel_sorted) * 0.82)] if vel_sorted else 100
    noise = [0] * total
    last_hit = -99
    for f in range(total):
        hits = onsets[f]
        if not hits:
            continue
        chord = len(hits) >= 3
        bass_hit = bass_on[f]
        strong = max(v for _p, v in hits) >= strong_vel
        downbeat = f in bar_frames or any(abs(f - b) <= 1 for b in bar_frames)
        beat = f in beat_frames or any(abs(f - b) <= 1 for b in beat_frames)
        kind = 0
        if chord and (downbeat or strong or len(hits) >= 4):
            kind = NOISE_SNARE
        elif bass_hit and downbeat:
            kind = NOISE_KICK
        elif strong and beat and (lead_on[f] or bass_hit):
            kind = NOISE_TICK
        elif chord:
            kind = NOISE_TICK
        if not kind:
            continue
        gap = 4 if kind == NOISE_SNARE else 6
        if f - last_hit < gap:
            continue
        noise[f] = kind
        last_hit = f
    return noise


def _paint_mono(framed, choose, total):
    grid = [0] * total
    onsets = [False] * total
    for start, end, pitch in framed:
        for f in range(max(0, start), min(total, end)):
            cur = grid[f]
            if cur == 0 or choose(cur, pitch) == pitch:
                if grid[f] != pitch and start == f:
                    onsets[f] = True
                elif start == f and grid[f] == pitch:
                    onsets[f] = True
                grid[f] = pitch if cur == 0 else choose(cur, pitch)
                if start == f:
                    onsets[f] = True
    return grid, onsets


def arrange(song, voices=4):
    if voices not in (2, 4):
        raise MidiError("voices must be 2 or 4")

    folded_count = 0
    framed_notes = []
    velocities = []
    total = 1
    for note in song.notes:
        pitch, folded = fold_pitch(note.pitch)
        if folded:
            folded_count += 1
        sf, ef = _frame_span(note.start, note.end, song.tempos, song.division)
        framed_notes.append((sf, ef, pitch, note.velocity, note.pitch))
        velocities.append(note.velocity)
        total = max(total, ef)
    total = max(total, int(round(tick_to_seconds(song.track_end, song.tempos, song.division) * VBLANK_HZ)))
    if total < 1:
        total = 1

    if voices == 2:
        lead_src, bass_src = assign_two_voices(song.parts)
        lead_f = []
        bass_f = []
        for start, end, pitch in lead_src:
            folded, _ = fold_pitch(pitch)
            sf, ef = _frame_span(start, end, song.tempos, song.division)
            lead_f.append((sf, ef, folded))
            total = max(total, ef)
        for start, end, pitch in bass_src:
            folded, _ = fold_pitch(pitch)
            sf, ef = _frame_span(start, end, song.tempos, song.division)
            bass_f.append((sf, ef, folded))
            total = max(total, ef)
        lead, lead_on = _paint_mono(lead_f, max, total)
        bass, bass_on = _paint_mono(bass_f, min, total)
        harmony = [0] * total
        harm_on = [False] * total
        noise = [0] * total
        sounding_sets = []
        for f in range(total):
            sounding_sets.append({p for p in (lead[f], bass[f]) if p})
    else:
        sounding = [[] for _ in range(total)]
        onsets = [[] for _ in range(total)]
        for sf, ef, pitch, vel, _raw in framed_notes:
            if 0 <= sf < total:
                onsets[sf].append((pitch, vel))
            for f in range(max(0, sf), min(total, ef)):
                sounding[f].append(pitch)

        lead = [0] * total
        harmony = [0] * total
        bass = [0] * total
        lead_on = [False] * total
        harm_on = [False] * total
        bass_on = [False] * total
        prev_h = 0
        sounding_sets = []

        for f in range(total):
            pitches = sorted(set(sounding[f]))
            sounding_sets.append(set(pitches))
            started = {p for p, _vel in onsets[f]}
            if not pitches:
                prev_h = 0
                continue
            top = pitches[-1]
            low = pitches[0]
            lead[f] = top
            lead_on[f] = top in started
            if low != top:
                bass[f] = low
                bass_on[f] = low in started
            remain = [p for p in pitches if p != top and p != low]
            if remain:
                chosen = _choose_harmony(remain, prev_h)
                harmony[f] = chosen
                harm_on[f] = chosen in started
                prev_h = chosen
            else:
                prev_h = 0

        # Two-hand textures often leave pulse 2 empty. Fill from the bass an
        # octave up when that pitch is free, so four voices stay in use.
        filled = 0
        for f in range(total):
            if harmony[f] or not bass[f]:
                continue
            candidate = bass[f] + 12
            if candidate > 72:
                candidate = bass[f]
            if candidate and candidate != lead[f] and candidate != bass[f]:
                harmony[f] = candidate
                harm_on[f] = bass_on[f]
                filled += 1
        beat_frames, bar_frames = _meter_marks(song, total)
        noise = _noise_grid(total, onsets, bass_on, lead_on, velocities, beat_frames, bar_frames)

    dropped = 0
    for sf, ef, pitch, _vel, _raw in framed_notes:
        heard = False
        for f in range(max(0, sf), min(total, ef)):
            if pitch in (lead[f], harmony[f], bass[f]):
                heard = True
                break
        if not heard:
            dropped += 1

    silent = []
    grids = {
        "pulse1": lead,
        "pulse2": harmony,
        "wave": bass,
        "noise": noise,
    }
    onsets_map = {
        "pulse1": lead_on,
        "pulse2": harm_on,
        "wave": bass_on,
    }
    if voices == 2:
        silent = ["pulse2", "noise"]
    else:
        if not any(harmony):
            silent.append("pulse2")
        if not any(noise):
            silent.append("noise")
        filled = filled if voices == 4 else 0

    if voices == 2:
        filled = 0

    if not any(lead) and not any(bass):
        raise MidiError("arrangement collapsed to silence")

    return {
        "voices": voices,
        "frames": total,
        "seconds": total / VBLANK_HZ,
        "grids": grids,
        "onsets": onsets_map,
        "folded": folded_count,
        "dropped": dropped,
        "percussion_dropped": song.percussion_dropped,
        "harmony_filled_frames": filled,
        "silent_voices": silent,
        "tempo_uspq": song.tempos[0][1],
        "bpm": 60_000_000 / song.tempos[0][1],
        "input_notes": len(song.notes),
    }
