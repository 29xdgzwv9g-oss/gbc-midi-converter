"""Standalone MIDI to Game Boy Color converter.

Reads a Standard MIDI file, arranges it for the Game Boy's four sound
channels, and writes an hUGEDriver C song plus a hUGETracker .uge file.
"""

from .convert import ConvertError, convert_midi, export_conversion

__all__ = ["ConvertError", "convert_midi", "export_conversion"]
__version__ = "0.1.0"
