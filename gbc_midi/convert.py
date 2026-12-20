"""Convert a MIDI file into an hUGEDriver song pack."""
from __future__ import annotations

import re
from pathlib import Path

from .arrange import arrange
from .huge_c import c_ident, emit_c, emit_header
from .midi import MidiError, parse_midi
from .preview import mix_preview, write_wav
from .timing import VBLANK_HZ
from .tracker import build_song
from .uge import write_uge


class ConvertError(ValueError):
    pass


def _safe_stem(name):
    stem = Path(name).stem
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._")
    return stem or "song"


def report_lines(arrangement, song, source_name):
    lines = [
        "Source: %s" % source_name,
        "Voices: %d" % arrangement["voices"],
        "Loop: %s" % ("on" if song["loop"] else "off"),
        "Length: %d vblank frames (%.2f s at %.2f Hz)"
        % (arrangement["frames"], arrangement["seconds"], VBLANK_HZ),
        "Tracker length: %d rows, %d ticks/row (about %.2f s)"
        % (song["music_rows"], song["ticks_per_row"], song["quantized_seconds"]),
        "Input notes: %d" % arrangement["input_notes"],
        "Notes folded into C2-B7: %d" % arrangement["folded"],
        "Notes dropped by voice reduction: %d" % arrangement["dropped"],
        "Percussion notes dropped: %d" % arrangement["percussion_dropped"],
        "Orders: %d" % song["order_count"],
        "Unique patterns: %d" % len(song["patterns"]),
    ]
    if arrangement["voices"] == 4:
        lines.append("Harmony frames filled from bass: %d" % arrangement["harmony_filled_frames"])
    if arrangement["silent_voices"]:
        lines.append("Silent voices: %s" % ", ".join(arrangement["silent_voices"]))
    if arrangement["voices"] == 2:
        lines.append("Two-voice mode leaves pulse 2 and noise silent for sound effects.")
    lines.append("WAV preview is an approximation of Game Boy sound.")
    return lines


def convert_midi(path, voices=4, loop=False):
    path = Path(path)
    if path.suffix.lower() not in (".mid", ".midi"):
        raise ConvertError("expected a .mid or .midi file")
    if not path.is_file():
        raise ConvertError("MIDI file not found: %s" % path)
    try:
        song_midi = parse_midi(path.read_bytes())
        arrangement = arrange(song_midi, voices=voices)
        tracker = build_song(arrangement, loop=loop)
    except MidiError as exc:
        raise ConvertError(str(exc)) from exc
    ident = c_ident(_safe_stem(path.name))
    report = report_lines(arrangement, tracker, path.name)
    return {
        "source": path,
        "ident": ident,
        "stem": _safe_stem(path.name),
        "voices": voices,
        "loop": loop,
        "arrangement": arrangement,
        "song": tracker,
        "report": report,
        "c_source": emit_c(ident, path.name, tracker, report),
        "header": emit_header(ident),
    }


def export_conversion(result, out_dir, write_preview=True):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = result["stem"]
    written = {}
    c_path = out_dir / ("%s.c" % stem)
    h_path = out_dir / ("%s.h" % stem)
    uge_path = out_dir / ("%s.uge" % stem)
    report_path = out_dir / ("%s.report.txt" % stem)
    c_path.write_text(result["c_source"])
    h_path.write_text(result["header"])
    write_uge(
        uge_path,
        result["song"],
        title=stem,
        comment="voices=%d loop=%s" % (result["voices"], "on" if result["loop"] else "off"),
    )
    report_path.write_text("\n".join(result["report"]) + "\n")
    written["c"] = c_path
    written["h"] = h_path
    written["uge"] = uge_path
    written["report"] = report_path
    if write_preview:
        wav_path = out_dir / ("%s.preview.wav" % stem)
        write_wav(wav_path, mix_preview(result["arrangement"]))
        written["wav"] = wav_path
    import_src = Path(__file__).resolve().parent.parent / "IMPORT.md"
    if import_src.is_file():
        dest = out_dir / "IMPORT.md"
        dest.write_text(import_src.read_text())
        written["import"] = dest
    return written
