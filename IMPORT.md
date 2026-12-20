# Import a converted song

The converter writes hUGEDriver data. The receiving project needs hUGEDriver
already. This pack does not include the driver, a player for Torque-style
note tables, or a test ROM.

## Files

- `song.c` / `song.h` — GBDK C song, symbol name taken from the MIDI file name
- `song.uge` — hUGETracker song, also usable from GB Studio
- `song.report.txt` — length, folded notes, dropped notes
- `song.preview.wav` — desktop approximation of Game Boy sound

## GBDK

1. Add hUGEDriver to the project (`hUGEDriver.h` and the driver object or library).
2. Copy `song.c` and `song.h` into the project and compile `song.c`.
3. Enable sound, start the song, and tick the driver once per VBlank:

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

Replace `song` with the symbol in the generated `.h` file.

Call `hUGE_dosound` from VBlank, or from the main loop after `wait_vbl_done()`.
Do not call it from both.

## Two-voice songs

Two-voice exports leave pulse 2 and noise empty so a game can keep those
channels for sound effects. After `hUGE_init`, mute them if the game writes
sound effects to channels 2 and 4:

```c
hUGE_mute_channel(HT_CH2, HT_CH_MUTE);
hUGE_mute_channel(HT_CH4, HT_CH_MUTE);
```

Unmute before starting a four-voice song.

## Loop

Loop is off by default. A one-shot song jumps to a silent order and stays
there. Check the Loop box, or pass `--loop`, to wrap back to the start.

## .uge

Open the `.uge` file in hUGETracker to inspect or edit the arrangement, then
export GBDK C or RGBDS assembly from the tracker if you prefer that path.
GB Studio can import the same `.uge` file as a song asset.

## Limits

- Each Game Boy channel plays one note at a time. Chords are reduced.
- Notes outside C2–B7 are folded by octaves.
- General MIDI percussion is dropped. Four-voice mode invents noise hits
  from chords and downbeats.
- Timing is quantized to tracker rows. The WAV preview follows the finer
  vblank arrangement and is still only an approximation of the hardware.
- hUGEDriver allows at most 127 orders. Very long songs use longer rows.
