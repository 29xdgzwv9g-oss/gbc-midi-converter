"""Command-line entry for the converter and the desktop window."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .convert import ConvertError, convert_midi, export_conversion


def build_parser():
    parser = argparse.ArgumentParser(
        description="Convert a MIDI file to hUGEDriver C and .uge for Game Boy Color."
    )
    parser.add_argument("midi", nargs="?", help="input .mid or .midi file")
    parser.add_argument("-o", "--out", help="output folder (default: beside the MIDI file)")
    parser.add_argument("--voices", type=int, choices=(2, 4), default=4)
    parser.add_argument("--loop", action="store_true", help="loop the song (off by default)")
    parser.add_argument("--no-preview", action="store_true", help="skip the WAV preview")
    parser.add_argument("--gui", action="store_true", help="open the desktop window")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.gui or not args.midi:
        from .gui import run_gui
        run_gui(args.midi)
        return 0

    midi_path = Path(args.midi)
    out_dir = Path(args.out) if args.out else midi_path.with_suffix("")
    try:
        result = convert_midi(midi_path, voices=args.voices, loop=args.loop)
        written = export_conversion(result, out_dir, write_preview=not args.no_preview)
    except ConvertError as exc:
        print("%s: %s" % (midi_path, exc), file=sys.stderr)
        return 1

    for line in result["report"]:
        print(line)
    for key in ("c", "h", "uge", "report", "wav", "import"):
        if key in written:
            print("wrote", written[key])
    return 0


if __name__ == "__main__":
    sys.exit(main())
