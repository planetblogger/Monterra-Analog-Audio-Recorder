# Monterra Analog Audio Recorder – start and command line
# License: GPL-3.0-or-later
import os
import sys

from . import VERSION
from .texts import _

NAME = "Monterra Analog Audio Recorder"


def no_wayland():
    """Say why nothing opens – in the terminal and as a message on the desktop"""
    text = _("Monterra Analog Audio Recorder needs the Wayland session: choose “Cinnamon (Wayland)” on the login screen.")
    print(text, file=sys.stderr)
    try:
        from gi.repository import Gio, GLib
        Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
            GLib.Variant("(susssasa{sv}i)", (NAME, 0, "monterra-analog-audio-recorder", NAME, text, [], {}, 12000)), None, 0, 3000, None)
    except Exception:                          # noqa: BLE001 – no desktop there, the terminal has the text
        pass
    return 1


def main():
    if "--version" in sys.argv:
        print(NAME, VERSION)
        return 0
    if "--help" in sys.argv or "-h" in sys.argv:
        print("monterra-analog-audio-recorder [--play | --version | --cover ARTIST ALBUM | --cut FILE [ARTIST ALBUM]]\n  --play   " + _("start playing at once")
              + "\n  --cover  " + _("look for a cover and show every step")
              + "\n  --cut    " + _("separate a kept original into tracks once more"))
        return 0
    if "--cut" in sys.argv:
        from .again import cut_again
        return cut_again(*(sys.argv[sys.argv.index("--cut") + 1:] + ["", "", ""])[:3])
    if "--cover" in sys.argv:
        from .cover import show
        return show(*(sys.argv[sys.argv.index("--cover") + 1:] + ["", ""])[:2])
    if not os.environ.get("WAYLAND_DISPLAY"):
        return no_wayland()
    before = os.environ.get("GDK_BACKEND")     # must be set before Gdk is loaded, programs started later do not get it
    os.environ["GDK_BACKEND"] = "wayland"
    from . import window
    if before is None:
        del os.environ["GDK_BACKEND"]
    else:
        os.environ["GDK_BACKEND"] = before
    if window.Gdk.Display.get_default() is None:
        return no_wayland()
    return window.run("--play" in sys.argv)
