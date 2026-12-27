# Monterra Analog Audio Recorder – recording to WAV or MP3 beside the playback
# License: GPL-3.0-or-later
# A side branch of the running pipeline. Trouble with the disk ends the recording, never the playback.
import os
import re
import struct
import threading
import time

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

FORMATS = {                                    # ending, sample format, bytes per second
    "wav16": ("wav", "S16LE", 192000),
    "wav24": ("wav", "S24LE", 288000),
    "mp3-320": ("mp3", "S16LE", 40000),
    "mp3-192": ("mp3", "S16LE", 24000),
}
WAV_LIMIT = 4_000_000_000                      # a WAV file cannot be larger than 4 GiB – a new one is begun
BUFFER_S = 30                                  # so long a slow disk may take a break
WAIT_S = 3


def music_folder():
    base = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_MUSIC) or os.path.expanduser("~")
    return os.path.join(base, "Monterra Analog Audio Recorder")


def clean(name):
    """Text that is allowed as a file name everywhere"""
    name = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    while len(name.encode()) > 150:
        name = name[:-1]
    return name.strip(" .") or "_"


def file_for(folder, name, ending, original=None):
    """A new name, nothing is ever overwritten. original: addition for the untouched recording; then gives both paths"""
    stem = (clean(name) + time.strftime(" %Y-%m-%d %H.%M.%S")).strip()
    one, n = stem, 2
    while any(os.path.lexists(os.path.join(folder, one + more + "." + e)) for more in ("", " (%s)" % original) for e in ("wav", "mp3")):
        one, n = "%s (%d)" % (stem, n), n + 1
    path = os.path.join(folder, one + "." + ending)
    return (path, os.path.join(folder, "%s (%s).wav" % (one, original))) if original else path


class Recorder:
    def __init__(self, pipe, tee, path, kind):
        """Raises OSError when the file cannot be made"""
        self.pipe, self.tee, self.path, self.kind = pipe, tee, path, kind
        self.name, self.job = os.path.basename(path), None       # shown name; what to do with the finished file
        self.dead = self.gaps = self.begun = False                # begun: sound has arrived
        self.error = ""
        self.done = threading.Event()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
        ending, sample, rate = FORMATS[kind]
        self.rate = rate
        make = Gst.ElementFactory.make
        queue, conv, caps, enc, sink = parts = (
            make("queue"), make("audioconvert"), make("capsfilter"),
            make("wavenc" if ending == "wav" else "lamemp3enc"), make("filesink"))
        for k, v in (("max-size-buffers", 0), ("max-size-bytes", 0), ("max-size-time", BUFFER_S * Gst.SECOND), ("leaky", 2)):
            queue.set_property(k, v)
        queue.connect("overrun", lambda _q: setattr(self, "gaps", True))
        caps.set_property("caps", Gst.Caps.from_string("audio/x-raw,format=" + sample))
        if ending == "mp3":
            enc.set_property("target", 1)      # fixed bit rate
            enc.set_property("cbr", True)
            enc.set_property("bitrate", int(kind[4:]))
        sink.set_property("location", path)
        sink.set_property("sync", False)
        sink.set_property("async", False)
        sink.set_property("buffer-mode", 2)    # write at once: what waits in a buffer when the file is closed can be lost
        sink.get_static_pad("sink").add_probe(Gst.PadProbeType.EVENT_DOWNSTREAM, self._event)
        self.bin = Gst.Bin.new("recording")
        for e in parts:
            self.bin.add(e)
        for a, b in zip(parts, parts[1:]):
            a.link(b)
        self.pad = Gst.GhostPad.new("sink", queue.get_static_pad("sink"))
        self.bin.add_pad(self.pad)
        pipe.add(self.bin)
        self.bin.sync_state_with_parent()
        self.out = tee.request_pad_simple("src_%u")
        self.out.add_probe(Gst.PadProbeType.BUFFER, self._buffer)
        self.out.link(self.pad)

    def _buffer(self, _pad, _info):
        self.begun = True
        return Gst.PadProbeReturn.DROP if self.dead else Gst.PadProbeReturn.OK

    def _event(self, _pad, info):
        if info.get_event().type == Gst.EventType.EOS:
            self.done.set()
        return Gst.PadProbeReturn.OK

    def owns(self, element):
        while element:
            if element == self.bin:
                return True
            element = element.get_parent()
        return False

    def fail(self, text):
        """Called from the writing thread before the error travels upwards: cut the branch off"""
        self.dead, self.error = True, text or "?"

    def finish(self):
        """Write the end of the file and take the branch away; True = the file is complete"""
        self.out.unlink(self.pad)
        self.tee.release_request_pad(self.out)
        good = False
        if not self.begun and not self.dead:   # stopped at once: there is nothing to keep
            self.bin.set_state(Gst.State.NULL)
            self.pipe.remove(self.bin)
            try:
                os.unlink(self.path)
            except OSError:                    # the drive is gone
                pass
            return False
        if not self.dead:
            self.pad.send_event(Gst.Event.new_eos())
            good = self.done.wait(WAIT_S)
        if good or self.dead:
            self.bin.set_state(Gst.State.NULL)
            self.pipe.remove(self.bin)
        else:                                  # the drive does not answer: leave the branch alone, waiting would block
            self.bin.set_locked_state(True)
            self.error = "timeout"
        return good


# ---------------------------------------------------------------- title and cover for the finished file
def id3(artist, album, title, cover, place=""):
    """ID3v2.3 tag as bytes"""
    def frame(name, data):
        return name + struct.pack(">IH", len(data), 0) + data

    def text(s):
        return b"\x01" + s.encode("utf-16")
    body = b"".join(frame(n, text(s)) for n, s in ((b"TIT2", title), (b"TPE1", artist), (b"TALB", album), (b"TRCK", place)) if s)
    if cover:
        kind = b"image/png" if cover[:4] == b"\x89PNG" else b"image/jpeg"
        body += frame(b"APIC", b"\x00" + kind + b"\x00\x03\x00" + cover)
    n = len(body)
    return b"ID3\x03\x00\x00" + bytes((n >> s) & 127 for s in (21, 14, 7, 0)) + body


def tag_mp3(path, tag):
    """The tag stands before the sound: written into a new file that then takes the place of the old one"""
    with open(path, "rb") as a, open(path + ".new", "wb") as b:
        b.write(tag)
        while True:
            part = a.read(1 << 20)
            if not part:
                break
            b.write(part)
    os.replace(path + ".new", path)


def tag_wav(path, artist, album, title, tag, place=""):
    """Appended behind the sound, which stays untouched: once as INFO texts, once as ID3 with the cover –
    programs read the one or the other"""
    def chunk(name, data):
        return name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) & 1)
    info = b"".join(chunk(n, s.encode() + b"\0") for n, s in ((b"INAM", title), (b"IART", artist), (b"IPRD", album), (b"ITRK", place)) if s)
    more = chunk(b"LIST", b"INFO" + info) + chunk(b"id3 ", tag)
    with open(path, "r+b") as f:
        head = f.read(12)
        size = f.seek(0, os.SEEK_END)
        if head[:4] != b"RIFF" or head[8:] != b"WAVE" or size + len(more) + 1 >= 1 << 32:
            raise OSError("not a complete WAV file")
        f.write(b"\0" * (size & 1) + more)
        end = f.tell()
        f.flush()
        os.fsync(f.fileno())
        f.seek(4)                              # last of all the new length: until then the file is as it was
        f.write(struct.pack("<I", end - 8))


def _tags(path, artist, album, title, cover, picture, place=""):
    if os.path.islink(path) or not (artist or album or title or cover):
        return                                 # a link is the stand-in for a kept original, see again.py
    name = title or os.path.splitext(os.path.basename(path))[0]
    tag = id3(artist, album, name, cover, place)
    try:
        if path.endswith(".mp3"):
            tag_mp3(path, tag)
            return
        tag_wav(path, artist, album, name, tag, place)
        if cover and picture:
            with open(os.path.splitext(path)[0] + (".png" if cover[:4] == b"\x89PNG" else ".jpg"), "xb") as f:
                f.write(cover)
    except OSError as e:                       # the recording itself is untouched
        print("tags:", e)
        if os.path.exists(path + ".new"):
            os.unlink(path + ".new")


def complete(path, artist, album, title, cover, then, job=None, lists=None):
    """In the background: separate or cut the recording if wanted, then artist, album, title and cover go into the files.
    WAV also gets the cover as a picture beside it. job: target, bitrate, keep, split – see Engine; lists: tracks.sheets.
    then(result): {"path", "problem", "count", "seconds", "doubt", "known", "tracks", "artist", "cut"}; count None = nothing was cut"""
    def one():
        from . import tracks
        count, seconds, made = tracks.join(path, job["target"], job["bitrate"], job["keep"], lists)
        for n, p in enumerate(made):
            _tags(p, artist, album, title, cover, n == 0)
        return {"path": job["target"], "count": count, "seconds": seconds}

    def many():
        from . import tracks
        base, ending = os.path.splitext(os.path.basename(job["target"]))
        got = tracks.split(path, clean, base, " – ".join(w for w in (artist, album) if w), title, ending[1:], job["bitrate"], job["keep"], lists,
                           job.get("folder"))
        if not got:
            return None
        found, doubt, known, more = got
        for t in found:
            _tags(t["path"], t["artist"] or artist, album, t["title"], cover, False, str(t["place"]))
        for p in more:
            _tags(p, artist, album, title, cover, False)
        folder = os.path.dirname(found[0]["path"])
        if cover:
            try:
                with open(os.path.join(folder, "cover" + (".png" if cover[:4] == b"\x89PNG" else ".jpg")), "xb") as f:
                    f.write(cover)
            except OSError:                    # there from the first side
                pass
        return {"path": found[0]["path"], "count": len(found), "seconds": sum(t["end"] - t["start"] for t in found), "doubt": doubt,
                "known": known, "tracks": True}

    def work():
        result = {"path": path, "problem": "", "count": None, "seconds": 0.0, "doubt": [], "known": False, "tracks": False, "artist": bool(artist), "cut": bool(job)}
        try:
            if job:
                result.update((many() if job["split"] else None) or one())
            else:
                _tags(path, artist, album, title, cover, True)
        except Exception as e:                 # noqa: BLE001 – whatever happened, the recording is still there
            print("cutting:", repr(e))
            result["problem"] = str(e) or repr(e)
            if os.path.exists(path):
                _tags(path, artist, album, title, cover, True)
        GLib.idle_add(lambda: then(result) and False)
    t = threading.Thread(target=work)          # not a daemon: the program waits for it when it is closed
    t.start()
    return t
