# Monterra Analog Audio Recorder – settings, saved a moment after the last change
# License: GPL-3.0-or-later
import json
import os

from gi.repository import GLib

FILE = os.path.join(GLib.get_user_config_dir(), "monterra-analog-audio-recorder", "settings.json")
DEFAULTS = {
    "deck": "record", "speed": "33", "size_cm": "30", "tape": "C60", "reel": "540",
    "nr": "off", "nr_level": 0.0, "nr_out": "off", "light": "warm",
    "input": "", "input_name": "", "output": "", "output_name": "",
    "gain": 0.0, "volume": 80, "balance": 0, "mute": False,
    "vu": -18, "buffer": "normal", "autoplay": False, "side": True,
    "format": "wav16", "folder": "", "cover": True,
    "trim": True, "result": "tracks", "original": True, "size": [1100, 716],
}
LIMITS = {"gain": (-20, 20), "volume": (0, 100), "balance": (-100, 100), "nr_level": (-12, 12)}
CHOICES = {"deck": ("record", "cassette", "tape"), "speed": ("33", "45"), "size_cm": ("30", "17"),
           "tape": ("C46", "C60", "C90", "C120"), "reel": ("270", "360", "540", "730"), "nr": ("off", "B", "C"), "nr_out": ("off", "B", "C"), "light": ("warm", "cool", "night"),
           "vu": (-20, -18, -14, -12, -9), "buffer": ("short", "normal", "safe"), "format": ("wav16", "wav24", "mp3-320", "mp3-192"),
           "result": ("tracks", "one")}


class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        self._timer = 0
        try:
            with open(FILE, encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(saved, dict):
            self.update({k: v for k, v in saved.items() if self._good(k, v)})
        self["mute"] = False                   # never start silent without a visible reason

    @staticmethod
    def _good(key, value):
        if key not in DEFAULTS:
            return False
        if key in LIMITS:
            return type(value) in (int, float) and LIMITS[key][0] <= value <= LIMITS[key][1]
        if key in CHOICES:
            return value in CHOICES[key]
        if key == "size":
            return isinstance(value, list) and len(value) == 2 and all(type(v) is int and 200 < v < 20000 for v in value)
        return type(value) is type(DEFAULTS[key])

    def __setitem__(self, key, value):
        if key in LIMITS:
            value = min(LIMITS[key][1], max(LIMITS[key][0], value))
        if self.get(key) == value:
            return
        super().__setitem__(key, value)
        if not self._timer:
            self._timer = GLib.timeout_add(800, self.save)

    def save(self):
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        try:
            os.makedirs(os.path.dirname(FILE), exist_ok=True)
            with open(FILE + ".new", "w", encoding="utf-8") as f:
                json.dump({k: v for k, v in self.items() if v != DEFAULTS[k]}, f, indent=1, ensure_ascii=False)
            os.replace(FILE + ".new", FILE)
        except OSError as e:
            print("settings:", e)
        return False
