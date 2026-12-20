"""Desktop window: drop or choose a MIDI file, convert, preview, save."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .convert import ConvertError, convert_midi, export_conversion
from .preview import mix_preview, write_wav

PREVIEW_LABEL = "WAV preview is an approximation of Game Boy sound."


def _enable_drop(widget, callback):
    try:
        widget.tk.call("package", "require", "tkdnd")
    except tk.TclError:
        return False

    def _drop(data):
        paths = widget.tk.splitlist(data)
        if paths:
            callback(paths[0])
        return "copy"

    widget.drop_target_register = None
    widget.tk.call("tkdnd::drop_target", "register", widget._w, "DND_Files")
    widget.dnd_bind = None
    cmd = widget._register(_drop)
    widget.tk.call("bind", widget._w, "<<Drop:DND_Files>>", cmd + " %D")
    return True


class ConverterApp:
    def __init__(self, root, initial=None):
        self.root = root
        self.root.title("GBC MIDI Converter")
        self.root.minsize(640, 520)
        self.midi_path = None
        self.result = None
        self.preview_wav = None
        self.player = None

        self.voices = tk.IntVar(value=4)
        self.loop = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Drop a .mid or .midi file here, or choose one.")

        pad = {"padx": 10, "pady": 6}
        outer = ttk.Frame(root, padding=12)
        outer.pack(fill=tk.BOTH, expand=True)

        self.drop = tk.Label(
            outer,
            text="Drop a MIDI file here",
            relief=tk.GROOVE,
            height=4,
            bg="#f4f1e8",
        )
        self.drop.pack(fill=tk.X, **pad)
        drop_ok = _enable_drop(self.drop, self.load_midi)
        _enable_drop(self.root, self.load_midi)
        if not drop_ok:
            self.drop.configure(text="Choose a MIDI file (drag and drop needs tkdnd)")

        row = ttk.Frame(outer)
        row.pack(fill=tk.X, **pad)
        ttk.Button(row, text="Choose MIDI…", command=self.choose_midi).pack(side=tk.LEFT)
        ttk.Radiobutton(row, text="Four voices", variable=self.voices, value=4).pack(side=tk.LEFT, padx=8)
        ttk.Radiobutton(row, text="Two voices (SFX on ch 2 and 4)", variable=self.voices, value=2).pack(side=tk.LEFT)
        ttk.Checkbutton(row, text="Loop", variable=self.loop).pack(side=tk.LEFT, padx=8)

        actions = ttk.Frame(outer)
        actions.pack(fill=tk.X, **pad)
        ttk.Button(actions, text="Convert", command=self.convert).pack(side=tk.LEFT)
        ttk.Button(actions, text="Preview", command=self.preview).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="Stop", command=self.stop_preview).pack(side=tk.LEFT)
        ttk.Button(actions, text="Save…", command=self.save).pack(side=tk.LEFT, padx=6)

        ttk.Label(outer, text=PREVIEW_LABEL).pack(anchor=tk.W, padx=10)
        ttk.Label(outer, textvariable=self.status).pack(anchor=tk.W, padx=10, pady=4)

        self.report = tk.Text(outer, height=16, wrap=tk.WORD)
        self.report.pack(fill=tk.BOTH, expand=True, padx=10, pady=6)
        self.report.insert("1.0", "The report will show length and notes folded or dropped.\n")
        self.report.configure(state=tk.DISABLED)

        if initial:
            self.load_midi(initial)

    def set_report(self, text):
        self.report.configure(state=tk.NORMAL)
        self.report.delete("1.0", tk.END)
        self.report.insert("1.0", text)
        self.report.configure(state=tk.DISABLED)

    def load_midi(self, path):
        path = Path(str(path).strip("{}"))
        if path.suffix.lower() not in (".mid", ".midi"):
            messagebox.showerror("Not a MIDI file", "Choose a .mid or .midi file.")
            return
        if not path.is_file():
            messagebox.showerror("Missing file", "Could not read %s" % path)
            return
        self.midi_path = path
        self.result = None
        self.status.set("Loaded %s" % path.name)
        self.drop.configure(text=path.name)
        self.set_report("Ready to convert %s.\n" % path)

    def choose_midi(self):
        path = filedialog.askopenfilename(
            title="Choose a MIDI file",
            filetypes=[("MIDI", "*.mid *.midi"), ("All files", "*.*")],
        )
        if path:
            self.load_midi(path)

    def convert(self):
        if not self.midi_path:
            messagebox.showinfo("No file", "Drop or choose a MIDI file first.")
            return
        try:
            self.result = convert_midi(
                self.midi_path,
                voices=int(self.voices.get()),
                loop=bool(self.loop.get()),
            )
        except ConvertError as exc:
            self.result = None
            messagebox.showerror("Conversion failed", str(exc))
            self.status.set("Conversion failed.")
            return
        self.set_report("\n".join(self.result["report"]) + "\n")
        self.status.set("Converted %s" % self.midi_path.name)

    def preview(self):
        if not self.result:
            self.convert()
        if not self.result:
            return
        self.stop_preview()
        tmp = Path(tempfile.mkdtemp(prefix="gbc-midi-"))
        wav_path = tmp / "preview.wav"
        write_wav(wav_path, mix_preview(self.result["arrangement"]))
        self.preview_wav = wav_path
        player = shutil.which("ffplay") or shutil.which("aplay") or shutil.which("paplay")
        if not player:
            messagebox.showinfo(
                "Preview written",
                "No audio player found. WAV saved at %s\n%s" % (wav_path, PREVIEW_LABEL),
            )
            return
        args = [player, str(wav_path)]
        if Path(player).name == "ffplay":
            args = [player, "-nodisp", "-autoexit", "-loglevel", "error", str(wav_path)]
        self.player = subprocess.Popen(args)
        self.status.set("Playing preview. %s" % PREVIEW_LABEL)

    def stop_preview(self):
        if self.player and self.player.poll() is None:
            self.player.terminate()
        self.player = None
        if self.result:
            self.status.set("Preview stopped.")

    def save(self):
        if not self.result:
            self.convert()
        if not self.result:
            return
        folder = filedialog.askdirectory(title="Save converted song")
        if not folder:
            return
        out_dir = Path(folder) / self.result["stem"]
        written = export_conversion(self.result, out_dir, write_preview=True)
        self.status.set("Saved to %s" % out_dir)
        messagebox.showinfo(
            "Saved",
            "Wrote:\n" + "\n".join(str(path.name) for path in written.values()),
        )


def run_gui(initial=None):
    root = tk.Tk()
    ConverterApp(root, initial=initial)
    root.mainloop()
