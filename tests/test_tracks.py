#!/usr/bin/env python3
"""Tests of finding tracks with a track list; needs python3-numpy and ffmpeg.   python3 tests/test_tracks.py"""
import os
import re
import subprocess
import time
import unittest

import numpy as np

from test_trim import RND, SR, Trim, music, quiet
from monterra_analog import tracks, trim


def album(sides, vinyl=True, lengths=True, media=1):
    """Like the answer of MusicBrainz"""
    out, n = [], 0
    for s, names in enumerate(sides):
        for i, (title, secs) in enumerate(names):
            n += 1
            out.append({"number": "%s%d" % ("AB"[s], i + 1) if vinyl else str(n), "title": title,
                        "length": round(secs * 1000) if lengths else None, "recording": {"length": None}})
    return {"media": [{"format": '12" Vinyl' if vinyl else "CD", "tracks": out}] * media}


A = [("One", 31), ("Two", 44), ("Three", 27), ("Four", 38)]
B = [("Five", 52), ("Six", 24), ("Seven", 33)]


def song(secs, kind, **k):
    return music(secs, kind=kind, **k)


class Tracks(Trim):
    def plan(self, parts, lists, **k):
        db = trim.loudness(self.write(parts, **k))
        begin = time.monotonic()
        got = tracks.plan(db, tracks.sheets(lists))
        self.assertLess(time.monotonic() - begin, 6)
        return got

    def check(self, got, want, by=0.7):
        """want: [(title, start, end)]"""
        self.assertEqual([t["title"] for t in got[0]], [w[0] for w in want])
        for t, (_n, a, b) in zip(got[0], want):
            self.assertTrue(abs(t["start"] - a) <= by and abs(t["end"] - b) <= by, (t["title"], t["start"], t["end"], a, b))

    # -- the inherited tests of trim need not run twice
    for _n in [n for n in dir(Trim) if n.startswith("test_")]:
        locals()[_n] = None

    def test_side_with_quiet_passage_and_pops(self):
        two = np.concatenate([song(20, 1), song(9, 1, db=-44), song(15.5, 1)])      # sounds like a gap, but is none
        got = self.plan([quiet(4), song(31.5, 0), quiet(2), two, quiet(.6), song(26.4, 2), quiet(3), song(38, 0, fade_out=8), quiet(9)],
                        [album([A, B])], events=[(2, .2, .5), (36.5, .02, .3)])
        self.check(got, [("One", 4, 35.5), ("Two", 37.5, 82), ("Three", 82.6, 109), ("Four", 112, 149.2)], 1.3)
        self.assertEqual((got[1], got[2]), ([], True))

    def test_second_side_and_other_editions(self):
        cd = album([A + B + [("Bonus", 60)]], vinyl=False)
        parts = [quiet(3), song(52.8, 0), quiet(2), song(24.3, 1), quiet(2), song(33, 2), quiet(6)]
        want = [("Five", 3, 55.8), ("Six", 57.8, 82.1), ("Seven", 84.1, 117.1)]
        for lists in ([album([A, B])], [cd], [album([A, B], lengths=False), cd]):
            got = self.plan(parts, lists)
            self.check(got, want)
            self.assertEqual([t["place"] for t in got[0]], [5, 6, 7])

    def test_joined_tracks(self):
        got = self.plan([quiet(3), song(31, 0), quiet(2), song(44, 1), song(27, 2), quiet(2), song(38, 0), quiet(5)], [album([A, B])])
        self.check(got, [("One", 3, 34), ("Two", 36, 80), ("Three", 80, 107), ("Four", 109, 147)], 3.2)
        self.assertEqual(got[1], ["Two"])
        self.assertEqual(got[0][1]["end"], got[0][2]["start"])
        self.assertEqual((got[0][1]["joined"], got[0][2]["joined"]), ((False, True), (True, False)))
        whole = self.plan([quiet(3), *[song(s, i) for i, (_t, s) in enumerate(A)], quiet(5)], [album([A, B])])
        self.assertEqual((len(whole[0]), len(whole[1])), (4, 3))

    def test_talking_before_the_music(self):
        got = self.plan([quiet(14), song(31, 0), quiet(2), song(44, 1), quiet(2), song(27, 2), quiet(2), song(38, 0), quiet(5)],
                        [album([A, B])], events=[(1 + i * .5, .4, .3) for i in range(14)])
        self.assertEqual([t["title"] for t in got[0]], ["One", "Two", "Three", "Four"])
        self.assertAlmostEqual(got[0][0]["start"], 13.9, delta=0.3)

    def test_wrong_speed(self):
        parts = [quiet(3)]
        for i, (_t, s) in enumerate(A):
            parts += [song(s * 1.022, i), quiet(1.8)]
        self.assertEqual([t["title"] for t in self.plan(parts, [album([A, B])])[0]], ["One", "Two", "Three", "Four"])

    def test_both_sides_in_one_go(self):
        parts = [quiet(3)]
        for i, (_t, s) in enumerate(A + B):
            parts += [song(s, i), quiet(2 if i != 3 else 45)]
        got = self.plan(parts, [album([A, B])], events=[(158, .3, .3), (190, .2, .4)])
        self.assertEqual([t["title"] for t in got[0]], [t for t, _s in A + B])
        self.assertAlmostEqual(got[0][3]["end"], 149.3, delta=0.8)
        self.assertAlmostEqual(got[0][4]["start"], 193.9, delta=0.8)

    def test_stopped_early(self):
        got = self.plan([quiet(3), song(31, 0), quiet(2), song(44, 1), quiet(2), song(27, 2), quiet(2), song(12, 0)], [album([A, B])])
        self.assertEqual([t["title"] for t in got[0]], ["One", "Two", "Three", "Four"])
        self.assertEqual(got[1], ["Four"])

    def test_other_album_is_not_believed(self):
        other = album([[("X", 61), ("Y", 22), ("Z", 47)], [("V", 35), ("W", 71)]])
        parts = [quiet(3), song(31, 0), quiet(2), song(44, 1), quiet(2), song(27, 2), quiet(2), song(38, 0), quiet(4)]
        got = self.plan(parts, [other])
        self.assertEqual(([t["title"] for t in got[0]], got[2]), ([""] * 4, False))
        self.assertFalse(self.plan(parts, [])[2])

    def test_many_random_albums(self):
        """Wrong lists must not fit by chance"""
        db = trim.loudness(self.write([quiet(3), song(214, 0), quiet(2), song(187, 1), quiet(2), song(251, 2), quiet(2), song(232, 0), quiet(4)]))
        wrong = 0
        for _i in range(150):
            names = [("T%d" % n, float(RND.uniform(150, 330))) for n in range(9)]
            wrong += tracks.match(db, tracks.sheets([album([names[:5], names[5:]])])) is not None
        self.assertLessEqual(wrong, 1)

    def test_artist_of_the_album(self):
        """For recordings where only the album was typed"""
        who = [{"name": "One", "joinphrase": " & ", "artist": {}}, {"name": "Two", "joinphrase": "", "artist": {}}]
        got = tracks.sheets([{"artist-credit": who, "media": [{"tracks": [{"title": "A", "length": 60000}]}]}, {"media": [{"tracks": [{"title": "B"}]}]}])
        self.assertEqual([x["artist"] for x in got], ["One & Two", ""])

    def test_without_lengths(self):
        parts = [quiet(3), song(52, 0), quiet(2), song(24, 1), quiet(2), song(33, 2), quiet(4)]
        got = self.plan(parts, [album([A, B], lengths=False)])
        self.assertEqual([t["title"] for t in got[0]], ["Five", "Six", "Seven"])
        self.assertFalse(self.plan(parts, [album([A[:3], B], lengths=False)])[2])       # both sides would do

    def test_files(self):
        parts = [quiet(3), song(31, 0), quiet(2), song(44, 1), song(27, 2), quiet(2), song(38, 0), quiet(5)]

        def clean(s):
            return re.sub(r"[/:]", " ", s)
        for ending, rate, keep in (("wav", 0, True), ("mp3", 192, True), ("wav", 0, False)):
            raw = self.write(parts, name="Base (Original).wav")
            found, doubt, known, more = tracks.split(raw, clean, "Base", "Me – AC/DC", "", ending, rate, keep, tracks.sheets([album([A, B])]))
            self.assertEqual((known, doubt, len(found)), (True, ["Two"], 4))
            folder = os.path.join(self.dir, "Base" if ending == "wav" and not keep else "Me – AC DC")
            self.assertEqual(sorted(p for p in os.listdir(folder) if p.endswith(ending)),
                             ["%02d – %s.%s" % (n + 1, t, ending) for n, (t, _s) in enumerate(A)])
            self.assertEqual(os.path.exists(raw), keep and not rate)
            self.assertTrue(all(os.path.exists(p) for p in more))
            for t in found:
                r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", t["path"]],
                                   capture_output=True, text=True)
                self.assertAlmostEqual(float(r.stdout), t["end"] - t["start"], delta=0.1)
        x, y = (self.read(os.path.join(self.dir, "Base", n)) for n in ("02 – Two.wav", "03 – Three.wav"))
        self.assertTrue(np.abs(x[-200:]).max() > 1000 and np.abs(y[:200]).max() > 1000, "no hole where the music goes on")

    def test_one_file_with_joined_tracks(self):
        raw = self.write([quiet(3), song(31, 0), quiet(2), song(44, 1), song(27, 2), quiet(2), song(38, 0), quiet(5)])
        count, secs, _made = tracks.join(raw, os.path.join(self.dir, "x.wav"), 0, True, tracks.sheets([album([A, B])]))
        self.assertEqual(count, 4)
        self.assertAlmostEqual(secs, 146, delta=0.6)
        x = np.abs(self.read(os.path.join(self.dir, "x.wav"))[:, 0].astype(int))
        loud = [x[i:i + SR // 5].max() for i in range(round(74 * SR), round(84 * SR), SR // 5)]
        self.assertGreater(min(loud), 1500, "no hole where the music goes on")

    def test_trouble_keeps_the_recording(self):
        raw = self.write([quiet(3), song(31, 0), quiet(2), song(44, 1), quiet(3)])
        real, calls = tracks.to_mp3, []

        def broken(s, target, b):
            calls.append(target)
            if len(calls) == 2:
                raise OSError("disk full")
            real(s, target, b)
        tracks.to_mp3 = broken
        try:
            with self.assertRaises(OSError):
                tracks.split(raw, str, "Base", "", "", "mp3", 192, False, [])
        finally:
            tracks.to_mp3 = real
        self.assertEqual(os.listdir(self.dir), [os.path.basename(raw)])


del Trim
if __name__ == "__main__":
    unittest.main()
