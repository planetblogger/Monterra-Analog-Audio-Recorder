# Monterra Analog Audio Recorder – --cut: separate a kept “(Original)” recording once more
# License: GPL-3.0-or-later
import os
import re
import tempfile

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from . import recorder, trim  # noqa: E402
from .cover import CoverSearch  # noqa: E402
from .settings import Settings  # noqa: E402
from .texts import _  # noqa: E402


def cut_again(path, artist, album):
    """The file itself is only read; the tracks are written beside it. Gives the exit code"""
    Gst.init(None)
    path, s, loop, found, results = os.path.abspath(path), Settings(), GLib.MainLoop(), {}, []
    if not os.path.isfile(path):
        print(_("File not found: %s") % path)
        return 1
    if artist or album:
        finder = CoverSearch(lambda state, data: state != "searching" and found.update(cover=data), listed=lambda x: (found.update(lists=x), loop.quit()))
        finder.search(artist, album)
        loop.run()
        artist = artist or (found.get("lists") or [{}])[0].get("artist", "")
        print(_("%d titles") % len(found["lists"][0]["tracks"]) if found.get("lists") else _("No track list found"))
    folder, name = os.path.split(path)
    base = re.sub(r" \((%s|Original)\)$" % re.escape(_("Original")), "", os.path.splitext(name)[0])
    kind = s["format"]
    with tempfile.TemporaryDirectory(prefix=".monterra-", dir=folder) as work:
        source = os.path.join(work, "source.wav")      # the work is done on this stand-in, which may be used up
        if path.lower().endswith(".mp3"):
            for _m in trim._run(trim._pipe("filesrc name=src ! mpegaudioparse ! mpg123audiodec ! audioconvert ! audio/x-raw,format=S16LE "
                                           "! wavenc ! filesink name=out", src=path, out=source)):
                pass
        else:
            os.symlink(path, source)
        job = {"target": recorder.file_for(folder, base, recorder.FORMATS[kind][0]), "bitrate": int(kind[4:]) if kind.startswith("mp3") else 0,
               "keep": False, "split": s["result"] == "tracks", "folder": folder}
        recorder.complete(source, artist, album, "", found.get("cover"), lambda r: (results.append(r), loop.quit()), job, found.get("lists"))
        loop.run()
    r = results[0]
    if r["problem"]:
        print(_("Recording failed: %s") % r["problem"])
        return 1
    print("%d Tracks: %s" % (r["count"], os.path.dirname(r["path"]) if r["tracks"] else r["path"]))
    return 0
