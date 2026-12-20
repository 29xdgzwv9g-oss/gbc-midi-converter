# GBC MIDI Converter

Desktop tool that turns a Standard MIDI file into a Game Boy Color song.
Drop or choose a `.mid` / `.midi` file, convert it, listen to a WAV preview,
and save hUGEDriver C plus a hUGETracker `.uge` file.

The receiving game needs [hUGEDriver](https://github.com/SuperDisk/hUGEDriver).
This repository does not ship the driver, a ROM, or sample MIDI files.

## What it does

- Reads MIDI format 0 or 1.
- Arranges the music for the Game Boy's four sound channels.
- Writes a song pack another GBDK, RGBDS, or GB Studio project can import.
- Reports song length and how many notes were folded or dropped.

Default arrangement uses all four voices:

| Channel | Role |
| --- | --- |
| Pulse 1 | Top line |
| Pulse 2 | Inner harmony |
| Wave | Bass |
| Noise | Hits invented from chords and downbeats |

Two-voice mode keeps pulse 1 and wave, and leaves pulse 2 and noise silent
so a game can use channels 2 and 4 for sound effects.

Loop is off by default. Check **Loop** when the song should repeat.

## Install and run

Python 3.9 or newer. The converter engine uses only the standard library.

Linux GUI:

```sh
sudo apt install python3 python3-tk tkdnd
```

`tkdnd` enables drag and drop. Without it, **Choose MIDI…** still works.

From this folder:

```sh
python3 gui.py
```

or:

```sh
python3 -m gbc_midi --gui
```

Command line:

```sh
python3 convert.py song.mid -o out/song
python3 convert.py song.mid -o out/song --voices 2 --loop
```

`--voices` is `4` (default) or `2`. `--loop` turns looping on. `--no-preview`
skips the WAV file.

Preview playback uses `ffplay`, `aplay`, or `paplay` if one of them is on
`PATH`. The WAV file is written either way.

Windows and macOS: install Python with Tcl/Tk, then run `python gui.py`.
Drag and drop on those systems needs a working `tkdnd` / TkDnD install;
the file picker does not.

## Drag-and-drop use

1. Start the window with `python3 gui.py`.
2. Drop a `.mid` or `.midi` file on the window, or click **Choose MIDI…**.
3. Leave **Four voices** selected, or switch to **Two voices** if the game
   keeps channels 2 and 4 for sound effects.
4. Leave **Loop** unchecked for a one-shot cue. Check it for music that
   should repeat.
5. Click **Convert**. The report shows length, folded notes, dropped notes,
   and dropped percussion.
6. Click **Preview** to hear the WAV approximation. Click **Stop** to end it.
7. Click **Save…** and pick a folder. The tool writes a subfolder named
   after the MIDI file.

The preview is labeled as an approximation. It is a desktop mix of square,
wave, and noise tones. It is not a capture from Game Boy hardware, and it
follows the vblank arrangement rather than the coarser tracker rows.

## Files a conversion writes

Saving `song.mid` creates a folder with:

| File | Purpose |
| --- | --- |
| `song.c` | hUGEDriver song for GBDK |
| `song.h` | `extern const hUGESong_t song;` |
| `song.uge` | hUGETracker / GB Studio song |
| `song.report.txt` | Length, folds, drops, voice mode |
| `song.preview.wav` | Approximate preview |
| `IMPORT.md` | Short GBDK import note |

The C symbol is the MIDI file name, cleaned to a C identifier. A file named
`title-theme.mid` becomes `title_theme`.

## Import into a GBDK project

1. Add hUGEDriver to the game. The usual GBDK path is `hUGEDriver.h` plus
   the driver library or object from a hUGEDriver release.
2. Copy `song.c` and `song.h` into the project and compile `song.c` with
   the rest of the game.
3. Turn sound on, start the song, and call `hUGE_dosound` once per VBlank.

```c
#include <gb/gb.h>
#include "hUGEDriver.h"
#include "song.h"

void main(void) {
    NR52_REG = 0x80;
    NR51_REG = 0xFF;
    NR50_REG = 0x77;

    __critical {
        hUGE_init(&song);
        add_VBL(hUGE_dosound);
    }

    while (1) {
        wait_vbl_done();
    }
}
```

Use the symbol from the generated header. Tick the driver from VBlank or
from the main loop after `wait_vbl_done()`, not from both.

Two-voice songs leave pulse 2 and noise empty. If the game plays sound
effects on those channels, mute them after `hUGE_init`:

```c
hUGE_mute_channel(HT_CH2, HT_CH_MUTE);
hUGE_mute_channel(HT_CH4, HT_CH_MUTE);
```

Unmute before a four-voice song.

The `.uge` file can be opened in hUGETracker, edited, and exported again as
GBDK C or RGBDS assembly. GB Studio can import the same `.uge` as a song.

More detail is in [IMPORT.md](IMPORT.md).

## Best practices

- Start from a clean MIDI with separate melody and bass parts when you can.
  Automatic arrangement has no track-mapping editor in this version.
- Prefer four voices for titles, menus, and cutscenes. Use two voices when
  gameplay needs channels 2 and 4 for effects.
- Listen to the preview, then read the report. A high drop count means the
  MIDI is denser than four monophonic channels can play.
- Keep one-shot stingers unlooped. Loop only music that should repeat.
- After import, audition on hardware or a cycle-accurate emulator. The WAV
  is a sketch, not a substitute for the driver.
- If the automatic reduction loses an important inner line, open the `.uge`
  in hUGETracker and edit that channel by hand.
- Very fast ornaments may collapse when notes are quantized to tracker rows.
  Slow the MIDI down, or thin the part, before converting.

## Limits

- MIDI reduction: each channel plays one note at a time. Extra chord tones
  are dropped. The report counts those drops.
- Pitch: notes outside C2–B7 fold by octaves into that range.
- Percussion: General MIDI channel 10 is dropped. Four-voice mode invents
  noise hits from chord onsets, bass downbeats, and strong velocities. Those
  hits are not the original drum track.
- Velocity, program change, pitch bend, and controllers are ignored. Each
  voice uses a fixed instrument.
- Timing follows the MIDI tempo map, then snaps to Game Boy vblank frames
  and again to hUGETracker rows. The row length is chosen from the starting
  tempo and kept long enough for hUGEDriver's 127-order limit.
- Format 2 MIDI and SMPTE timing are rejected.
- The WAV preview is an approximation of Game Boy sound.
- This version has no tracker editor, no MusicXML import, and no ROM preview.
- Long songs can still exceed a small ROM bank. Check the generated C size
  before adding it to a game.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests build tiny MIDI files in memory. They do not use downloaded songs.

## License

Use and modify this converter in your own Game Boy projects. Converted songs
keep whatever rights belong to the MIDI you supplied.
