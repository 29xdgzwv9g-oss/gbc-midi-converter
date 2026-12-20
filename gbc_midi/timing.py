"""Game Boy timing and pitch constants."""

# Game Boy Color vblank: 4.194304 MHz / (154 lines * 456 cycles).
VBLANK_HZ = 4194304 / 70224

# Internal pitched notes are 1 = C2 ... 72 = B7, matching the usual
# Game Boy period table. hUGEDriver stores the same pitches as 0..71.
MIDI_C2 = 36
MIDI_B7 = 107
MAX_DUR = 255

NOTE_FREQ = (
    44, 157, 263, 363, 457, 547, 631, 711, 786, 856, 923, 986, 1046, 1102, 1155, 1205, 1253, 1297,
    1339, 1379, 1417, 1452, 1486, 1517, 1547, 1575, 1602, 1627, 1650, 1673, 1694, 1714, 1732, 1750,
    1767, 1783, 1798, 1812, 1825, 1837, 1849, 1860, 1871, 1881, 1890, 1899, 1907, 1915, 1923, 1930,
    1936, 1943, 1949, 1954, 1959, 1964, 1969, 1974, 1978, 1982, 1985, 1989, 1992, 1995, 1998, 2001,
    2004, 2006, 2009, 2011, 2013, 2015,
)

# Packed wave RAM used by the preview renderer (32 nibbles).
WAVE_BYTES = (
    0x02, 0x46, 0x8A, 0xCE, 0xFF, 0xFE, 0xED, 0xDC, 0xBA, 0x98, 0x76, 0x54, 0x32, 0x10, 0x01, 0x12,
)

HUGE_NOTE_NAMES = (
    "C_3", "Cs3", "D_3", "Ds3", "E_3", "F_3", "Fs3", "G_3", "Gs3", "A_3", "As3", "B_3",
    "C_4", "Cs4", "D_4", "Ds4", "E_4", "F_4", "Fs4", "G_4", "Gs4", "A_4", "As4", "B_4",
    "C_5", "Cs5", "D_5", "Ds5", "E_5", "F_5", "Fs5", "G_5", "Gs5", "A_5", "As5", "B_5",
    "C_6", "Cs6", "D_6", "Ds6", "E_6", "F_6", "Fs6", "G_6", "Gs6", "A_6", "As6", "B_6",
    "C_7", "Cs7", "D_7", "Ds7", "E_7", "F_7", "Fs7", "G_7", "Gs7", "A_7", "As7", "B_7",
    "C_8", "Cs8", "D_8", "Ds8", "E_8", "F_8", "Fs8", "G_8", "Gs8", "A_8", "As8", "B_8",
)

NOISE_REST = 0
NOISE_TICK = 1
NOISE_SNARE = 2
NOISE_KICK = 3

# hUGEDriver stores order_cnt in a byte as order_count * 2, so 127 orders max.
MAX_ORDERS = 127
PATTERN_ROWS = 64
NO_NOTE = 90


def fold_pitch(midi_note):
    """Fold a MIDI pitch into 1..72 (C2..B7). Returns (note, folded)."""
    n = midi_note
    folded = False
    while n < MIDI_C2:
        n += 12
        folded = True
    while n > MIDI_B7:
        n -= 12
        folded = True
    return n - MIDI_C2 + 1, folded


def huge_note(internal_note):
    """Convert internal 1..72 to hUGEDriver 0..71."""
    if internal_note <= 0:
        return NO_NOTE
    return internal_note - 1
