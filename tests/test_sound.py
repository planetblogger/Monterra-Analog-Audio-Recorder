#!/usr/bin/env python3
"""Tests of recording, tags, cover search and needles; needs no sound card (a test tone replaces the grabber).
   python3 tests/test_sound.py"""
import http.server
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

TMP = tempfile.mkdtemp()
os.environ.update(XDG_CONFIG_HOME=TMP + "/c", XDG_CACHE_HOME=TMP + "/k")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from monterra_analog import cover, recorder  # noqa: E402
from monterra_analog.engine import Engine, Gst  # noqa: E402
from monterra_analog.panel import SWING, Needle  # noqa: E402
from gi.repository import GLib  # noqa: E402

Gst.init(None)
with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "assets", "hero-light.jpg"), "rb") as _f:
    JPG = _f.read()


def spin(until, secs=15):
    end = time.monotonic() + secs
    while not until() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.005)
    return until()


def source():
    p = Gst.parse_launch("audiotestsrc is-live=true freq=1000 volume=0.5 ! audio/x-raw,format=F32LE,channels=2,rate=48000 ! tee name=t ! "
                         "queue ! fakesink name=play sync=false signal-handoffs=true")
    p.count = 0
    p.get_by_name("play").connect("handoff", lambda *_a: setattr(p, "count", p.count + 1))
    p.set_state(Gst.State.PLAYING)
    p.get_state(2 * Gst.SECOND)
    return p, p.get_by_name("t")


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path], capture_output=True, text=True)
    return json.loads(r.stdout), r.stderr


class Recording(unittest.TestCase):
    def one(self, kind, secs=2.0):
        p, t = source()
        path = recorder.file_for(TMP, "A/B: Test", recorder.FORMATS[kind][0])
        r = recorder.Recorder(p, t, path, kind)
        time.sleep(secs)
        self.assertTrue(r.finish())
        n = p.count
        time.sleep(0.3)
        self.assertGreater(p.count, n, "playback goes on")
        p.set_state(Gst.State.NULL)
        return path

    def test_formats(self):
        for kind, codec in (("wav16", "pcm_s16le"), ("wav24", "pcm_s24le"), ("mp3-320", "mp3"), ("mp3-192", "mp3")):
            d, err = probe(self.one(kind))
            self.assertEqual(err, "")
            self.assertEqual(d["streams"][0]["codec_name"], codec)
            self.assertEqual((d["streams"][0]["channels"], d["streams"][0]["sample_rate"]), (2, "48000"))
            self.assertAlmostEqual(float(d["format"]["duration"]), 2.0, delta=0.3)

    def test_twice_in_a_row(self):
        p, t = source()
        for _i in range(5):
            r = recorder.Recorder(p, t, recorder.file_for(TMP, "row", "wav"), "wav16")
            time.sleep(0.2)
            self.assertTrue(r.finish())
        p.set_state(Gst.State.NULL)

    def test_stopped_at_once(self):
        p, t = source()
        p.set_state(Gst.State.PAUSED)          # no sound arrives
        path = recorder.file_for(TMP, "nothing", "wav")
        r = recorder.Recorder(p, t, path, "wav16")
        r.begun = False
        self.assertFalse(r.finish())
        self.assertFalse(os.path.exists(path))
        p.set_state(Gst.State.PLAYING)
        n = p.count
        time.sleep(0.4)
        self.assertGreater(p.count, n, "playback goes on")
        p.set_state(Gst.State.NULL)

    def test_names(self):
        a = recorder.file_for(TMP, "x" * 400 + "/..", "wav")
        self.assertLess(len(os.path.basename(a).encode()), 200)
        open(a, "w").close()
        self.assertNotEqual(recorder.file_for(TMP, "x" * 400 + "/..", "wav"), a)

    def sound(self, path):
        return subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a", "-f", "md5", "-"], capture_output=True, text=True).stdout

    def test_tags(self):
        for kind in ("mp3-320", "wav16", "wav24"):
            path = self.one(kind)
            before = self.sound(path)
            recorder.complete(path, "Björk", "Débüt", "Größe №5", JPG, lambda *_a: None).join()
            d, err = probe(path)
            self.assertEqual(err, "")
            tags = {k.lower(): v for k, v in d["format"]["tags"].items()}
            self.assertEqual((tags["artist"], tags["album"], tags["title"]), ("Björk", "Débüt", "Größe №5"))
            self.assertIn("mjpeg", {s["codec_name"] for s in d["streams"]}, kind)
            self.assertAlmostEqual(float(d["format"]["duration"]), 2.0, delta=0.3)
            self.assertEqual(self.sound(path), before, "sound unchanged")
            self.assertEqual(os.path.exists(path[:-4] + ".jpg"), kind != "mp3-320")
            if kind != "mp3-320":
                with open(path, "rb") as f:
                    self.assertEqual(int.from_bytes(f.read(8)[4:], "little") + 8, os.path.getsize(path))

    def test_tags_without_title(self):
        path = self.one("wav16", 0.5)
        recorder.complete(path, "A", "", "", None, lambda *_a: None).join()
        self.assertTrue(probe(path)[0]["format"]["tags"]["title"].startswith("A B"))
        size = os.path.getsize(path)
        recorder.complete(path, "", "", "", None, lambda *_a: None).join()
        self.assertEqual(os.path.getsize(path), size, "nothing typed, nothing written")

    def test_disk_full(self):
        """/dev/full cannot be written: the recording ends, the playback does not notice"""
        p, t = source()
        r = recorder.Recorder.__new__(recorder.Recorder)
        real = os.open
        os.open = lambda _p, *_a: real("/dev/null", os.O_WRONLY)
        try:
            r.__init__(p, t, "/dev/full", "wav24")
        finally:
            os.open = real
        p.get_bus().set_sync_handler(lambda _b, m, *_a: (m.type == Gst.MessageType.ERROR and r.owns(m.src) and r.fail("full"),
                                                         Gst.BusSyncReply.PASS)[1])
        end = time.monotonic() + 8
        while not r.dead and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(r.dead)
        n = p.count
        time.sleep(0.5)
        self.assertGreater(p.count, n + 5)
        self.assertFalse(r.finish())
        n = p.count
        time.sleep(0.5)
        self.assertGreater(p.count, n + 5)
        p.set_state(Gst.State.NULL)


class Cover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.asked, cls.refuse = [], {}         # path: codes to answer first

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                cls.asked.append((self.path, self.headers["User-Agent"]))
                body, code = b"", 200
                n = cls.refuse.get(self.path.split("?")[0], [])
                if n:
                    self.send_response(n.pop(0))
                    self.end_headers()
                    return
                if self.path.startswith("/find"):
                    hits = [] if "nothing" in self.path else [{"id": i, "score": s, "title": "Title " + i, "first-release-date": "1980-05", "primary-type": "Album",
                                                                 "secondary-types": ["Live"], "artist-credit": [{"name": "Al", "joinphrase": " & "}, {"artist": {"name": "Bo"}}]} for i, s in (("a", 100), ("b", 95), ("c", 90), ("d", 10))]
                    body = json.dumps({"release-groups": hits}).encode()
                elif self.path.startswith("/ed"):
                    at = int(self.path.split("offset=")[1])      # one edition per answer, as with very long albums
                    one = {"media": [{"format": '12" Vinyl' if at else "CD", "tracks": [
                        {"number": ("A%d" if at else "%d") % n, "title": "Song %d" % n, "length": None if at else 60000 * n} for n in (1, 2)]}]}
                    body = json.dumps({"release-count": 2, "releases": [one]}).encode()
                elif "/a/" in self.path:
                    code = 404
                else:
                    body = JPG + self.path.encode()
                self.send_response(code)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_a):
                pass
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % cls.server.server_port
        cover.ALBUMS, cover.PICTURES, cover.PAUSE = base + "/find", base + "/pic/%s/%d", 0.01
        cover.EDITIONS = base + "/ed"
        cover.TRIES = (0, 0.05, 0.05)
        cover.CACHE = TMP + "/covers"          # never the pictures of the user or of the last run

    def ask(self, *words):
        got, self.lists = [], []
        c = cover.CoverSearch(lambda s, d: got.append((s, d)), listed=self.lists.append)
        c.search(*words)
        self.assertTrue(spin(lambda: got[-1][0] != "searching" and self.lists))
        return c, got

    def test_found_and_cache(self):
        c, got = self.ask('A "B"', "Album & more")
        self.assertEqual(got[-1][0], "found")
        self.assertTrue(got[-1][1].endswith(b"/pic/b/500"))
        self.assertIsNotNone(cover.picture(got[-1][1]))
        self.assertIn("MonterraAnalogAudioRecorder", self.asked[0][1])
        n = len(self.asked)
        self.ask('A "B"', "Album & more")
        self.assertEqual(len(self.asked), n, "from the cache")

    def test_track_lists(self):
        self.ask("Lists", "x")
        first, second = self.lists[0]
        self.assertEqual((first["analog"], second["analog"]), (True, False))
        self.assertEqual(first["tracks"][1][:4], ["Song 2", 120.0, 2, "A"])       # length taken from the other edition
        n = len(self.asked)
        self.ask("Lists", "x")
        self.assertEqual((len(self.asked), len(self.lists[0])), (n, 2))
        self.refuse["/ed"] = [503] * 9
        self.assertEqual((self.ask("Lists", "y")[1][-1][0], self.lists), ("found", [[]]))
        self.refuse.clear()

    def test_none_and_offline(self):
        self.assertEqual(self.ask("", "nothing")[1][-1], ("none", None))
        old, cover.ALBUMS = cover.ALBUMS, "http://127.0.0.1:1/"
        self.assertEqual(self.ask("x", "y")[1][-1], ("offline", None))
        cover.ALBUMS = old

    def test_refused_for_a_moment(self):
        self.refuse.update({"/find": [503, 503], "/pic/b/500": [500]})
        self.assertTrue(self.ask("moment", "x")[1][-1][1].endswith(b"/pic/b/500"))

    def test_broken_pictures_are_skipped(self):
        for code in (403, 502):
            self.refuse["/pic/b/500"] = [code] * 9
            self.assertTrue(self.ask("broken", str(code))[1][-1][1].endswith(b"/pic/c/500"))
        self.refuse.clear()

    def test_busy(self):
        self.refuse["/find"] = [503] * 9
        c, got = self.ask("busy", "x")
        self.assertEqual(got[-1], ("busy", None))
        self.assertIn("503", c.reason)
        self.refuse.clear()
        n = len(got)
        c.again()
        spin(lambda: len(got) >= n + 2)
        self.assertEqual(got[-1][0], "found")

    def test_dead_address_first(self):
        port = self.server.server_port
        real = cover.socket.getaddrinfo
        cover.socket.getaddrinfo = lambda *_a: [(10, 1, 6, "", ("::1", port, 0, 0)), (2, 1, 6, "", ("127.0.0.1", 1)), (2, 1, 6, "", ("127.0.0.1", port))]
        try:
            cover.connect(("x", port)).close()
        finally:
            cover.socket.getaddrinfo = real

    def test_chosen_album(self):
        c, got = self.ask("Someone", "Chosen", "c")
        self.assertTrue(got[-1][1].endswith(b"/pic/c/500"))
        self.assertEqual(len(self.lists[0]), 2)
        n = len(self.asked)
        self.ask("Other spelling", "Chosen", "c")
        self.assertEqual(len(self.asked), n, "from the cache, whatever the text says")
        self.assertEqual(self.ask("Someone", "Chosen", "a")[1][-1], ("none", None))      # never the picture of another album
        self.assertEqual(len(self.lists[0]), 2)

    def test_list_of_albums(self):
        got, pictures = [], {}
        s = cover.AlbumSearch(lambda *a: got.append(a), pictures.__setitem__)
        s.search("Al", "list")
        self.assertTrue(spin(lambda: len(pictures) == 3))
        self.assertEqual([g[0] for g in got], ["searching", "found"])
        self.assertEqual(got[1][1][1], {"id": "b", "title": "Title b", "artist": "Al & Bo", "year": "1980", "kind": ["Album", "Live"]})
        self.assertEqual([a["id"] for a in got[1][1]], ["a", "b", "c"])
        self.assertIsNone(pictures["a"])
        self.assertTrue(pictures["b"].endswith(b"/pic/b/250"))
        del got[:]
        s.search("", "nothing")
        spin(lambda: len(got) == 2)
        self.assertEqual(got[-1], ("none", [], ""))
        self.refuse["/find"] = [503] * 9
        s.search("list", "busy")
        spin(lambda: len(got) == 4)
        self.refuse.clear()
        self.assertEqual((got[-1][0], "503" in got[-1][2]), ("busy", True))
        del got[:]
        s.search("first", "x")
        s.cancel()
        spin(lambda: False, 0.4)
        self.assertEqual([g[0] for g in got], ["searching"])

    def test_strange_answers(self):
        self.assertEqual(cover._read(b"no json"), [])
        self.assertEqual(cover._read(b"[]"), [])
        odd = cover._read(b'{"release-groups": [null, {"score": 100}, {"id": "x", "score": "99", "title": null, "artist-credit": null, "secondary-types": null}]}')
        self.assertEqual(odd, [{"id": "x", "title": "?", "artist": "", "year": "", "kind": []}])

    def test_only_newest(self):
        got = []
        c = cover.CoverSearch(lambda s, d: got.append(s))
        c.search("one", "1")
        c.search("two", "2")
        spin(lambda: "found" in got)
        spin(lambda: False, 0.4)
        self.assertEqual(got.count("found"), 1)

    def test_no_picture(self):
        self.assertIsNone(cover.picture(b"<html>"))


class Complaints(unittest.TestCase):
    def test_only_the_known_one_is_left_out(self):
        code = ("import sys, ctypes; sys.path.insert(0, %r)\n"
                "from monterra_analog import engine as e\n"
                "e.Gst.init(None); e.calm_gstreamer()\n"
                "g = ctypes.CDLL('libgstreamer-1.0.so.0'); g.gst_caps_new_empty.restype = ctypes.c_void_p\n"
                "g.gst_caps_append(ctypes.c_void_p(g.gst_caps_new_empty()), None); g.gst_caps_get_size(None)\n") % sys.path[0]
        text = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stderr
        self.assertNotIn("gst_caps_append", text)
        self.assertIn("gst_caps_get_size", text)


class Clocks(unittest.TestCase):
    def engine(self, rec=None):
        e = Engine.__new__(Engine)
        e.pipe, e.sink, self.ms = types.SimpleNamespace(get_clock=lambda: self.clock(0)), types.SimpleNamespace(), 0
        e.sink.provide_clock = lambda: self.clock(self.ms)
        e.apart, e._first, e.buffer, e.rec, e.armed, e._clocks, e._quiet, self.anew = 0.0, None, 120, rec, False, 1, 0.0, 0
        e._renew = lambda: setattr(self, "anew", self.anew + 1)
        return e

    @staticmethod
    def clock(ms):
        return types.SimpleNamespace(get_internal_time=lambda: 10 ** 12 + ms * 10 ** 6)

    def test_running_apart(self):
        for way in (1, -1):
            e = self.engine()
            for self.ms in (500, 500 + 20 * way, 500 + 60 * way):
                self.assertTrue(e._compare())
            self.assertEqual((self.anew, e.apart), (0, 60))
            self.ms = 500 + 80 * way
            self.assertFalse(e._compare())
            self.assertEqual(self.anew, 1)

    def test_tries_are_given_back(self):
        """A fault now and one in some hours do not add up"""
        e = self.engine()
        e.tries = 3
        e._compare_first()
        GLib.source_remove(e._clocks)
        self.assertEqual(e.tries, 0)

    def test_never_while_recording(self):
        e = self.engine(rec=object())
        for self.ms in (0, 100, 300):
            self.assertTrue(e._compare())
        self.assertEqual(self.anew, 0)


class Needles(unittest.TestCase):
    def test_vu(self):
        n = Needle()
        n.set(-21.01, -18)                     # sine with its peak at −18 dBFS = 0 VU
        zero = 10 ** (-3 / 20)
        self.assertAlmostEqual(n.target, zero, places=3)
        t, first, top = 0.0, None, 0.0
        while t < 2:
            n.step(1 / 60)
            t += 1 / 60
            top = max(top, n.x)
            if first is None and n.x >= 0.99 * zero:
                first = t
        self.assertAlmostEqual(first, 0.3, delta=0.02)
        self.assertTrue(1.010 <= top / zero <= 1.016, top / zero)
        self.assertAlmostEqual(n.angle, -SWING + 2 * SWING * zero, places=3)
        n.set(None, -18)
        while n.step(1 / 60):
            pass
        self.assertTrue(math.isclose(n.x, 0, abs_tol=1e-9))


if __name__ == "__main__":
    try:
        unittest.main(verbosity=1)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
