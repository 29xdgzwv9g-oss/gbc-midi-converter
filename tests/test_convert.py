import tempfile
import unittest
import wave
from pathlib import Path

from gbc_midi.convert import ConvertError, convert_midi, export_conversion
from gbc_midi.midi import MidiError, parse_midi
from gbc_midi.uge import read_uge_header
from tests.midi_bytes import chord_and_extremes, midi_file, simple_melody, track_chunk


class ParseTests(unittest.TestCase):
    def test_reads_format_1_notes_and_drops_percussion(self):
        song = parse_midi(simple_melody())
        self.assertEqual(song.division, 96)
        self.assertGreaterEqual(len(song.notes), 5)
        self.assertEqual(song.percussion_dropped, 1)
        self.assertTrue(all(note.channel != 9 for note in song.notes))

    def test_rejects_format_2(self):
        data = midi_file([track_chunk([])], fmt=2)
        with self.assertRaises(MidiError):
            parse_midi(data)


class ConvertTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.midi = self.dir / "melody.mid"
        self.midi.write_bytes(simple_melody())

    def tearDown(self):
        self.tmp.cleanup()

    def test_four_voice_export_writes_huge_files(self):
        result = convert_midi(self.midi, voices=4, loop=False)
        self.assertEqual(result["voices"], 4)
        self.assertFalse(result["loop"])
        self.assertIn("hUGESong_t", result["c_source"])
        self.assertIn("DN(", result["c_source"])
        self.assertNotIn("MidiSeq", result["c_source"])
        self.assertNotIn("SONG_", result["c_source"])
        out = self.dir / "out4"
        written = export_conversion(result, out)
        version, name, size = read_uge_header(written["uge"])
        self.assertEqual(version, 6)
        self.assertEqual(name, "melody")
        self.assertGreater(size, 1000)
        data = written["uge"].read_bytes()
        self.assertEqual(data[:4], b"\x06\x00\x00\x00")
        # Empty routine strings sit at the end: 16 * (uint32 length 1 + NUL).
        self.assertEqual(data[-16 * 5 :], (b"\x01\x00\x00\x00\x00") * 16)
        self.assertTrue(written["c"].is_file())
        self.assertTrue(written["wav"].is_file())
        with wave.open(str(written["wav"]), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertGreater(wav.getnframes(), 100)
        report = written["report"].read_text()
        self.assertIn("Percussion notes dropped: 1", report)
        self.assertIn("approximation", report.lower())

    def test_two_voice_mode_leaves_effect_channels_silent(self):
        result = convert_midi(self.midi, voices=2, loop=False)
        grids = result["arrangement"]["grids"]
        self.assertTrue(any(grids["pulse1"]))
        self.assertTrue(any(grids["wave"]))
        self.assertFalse(any(grids["pulse2"]))
        self.assertFalse(any(grids["noise"]))
        self.assertIn("pulse2", result["arrangement"]["silent_voices"])
        self.assertIn("Two-voice", "\n".join(result["report"]))

    def test_loop_flag_changes_the_end_jump(self):
        once = convert_midi(self.midi, voices=4, loop=False)
        looped = convert_midi(self.midi, voices=4, loop=True)
        self.assertIn("0xB", once["c_source"])
        self.assertIn("0xD01", looped["c_source"])
        self.assertEqual(once["song"]["order_count"], looped["song"]["order_count"] + 1)

    def test_fold_and_drop_counts(self):
        path = self.dir / "chord.mid"
        path.write_bytes(chord_and_extremes())
        result = convert_midi(path, voices=4, loop=False)
        self.assertGreaterEqual(result["arrangement"]["folded"], 2)
        self.assertGreaterEqual(result["arrangement"]["dropped"], 1)
        self.assertGreater(result["arrangement"]["frames"], 0)

    def test_rejects_non_midi_suffix(self):
        path = self.dir / "song.wav"
        path.write_bytes(b"not midi")
        with self.assertRaises(ConvertError):
            convert_midi(path)


if __name__ == "__main__":
    unittest.main()
