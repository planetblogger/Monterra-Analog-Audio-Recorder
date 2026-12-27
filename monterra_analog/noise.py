# Monterra Analog Audio Recorder – loads the noise reduction for cassettes (native/noise.c)
# License: GPL-3.0-or-later
import os
import platform

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

TYPES = ("off", "B", "C")
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", platform.machine(), "libmonterranoise.so")


def load():
    """True = the element can be used"""
    if not Gst.ElementFactory.find("monterranoise"):
        try:
            Gst.Registry.get().add_plugin(Gst.Plugin.load_file(FILE))
        except GLib.Error as e:
            print("noise reduction:", e.message)
    return bool(Gst.ElementFactory.find("monterranoise"))
