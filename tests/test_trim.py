#!/usr/bin/env python3
"""Tests of cutting with made-up records and tapes; needs python3-numpy and ffmpeg.   python3 tests/test_trim.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from monterra_analog import tracks, trim  # noqa: E402

trim.Gst.init(None)
SR = 48000
RND = np.random.default_rng(2)


def music(secs, db=-16, fade_in=0, fade_out=0, kind=0):
    t = np.arange(int(secs * SR)) / SR
    f = (220, 330, 147)[kind % 3]
    x = (np.sin(2 * np.pi * f * t) * (.55 + .45 * np.exp(-((t * 2) % 1) * 4)) + .5 * np.sin(2 * np.pi * f * 2.01 * t) * (.6 + .4 * np.sin(1.9 * t))
         + .3 * RND.normal(0, .3, len(t)) * np.exp(-((t * 4) % 1) * 8))
    x *= 10 ** (db / 20) / np.sqrt(np.mean(x * x))
    env = np.ones(len(t))
    if fade_in:
        env[:int(fade_in * SR)] = np.linspace(0, 1, int(fade_in * SR)) ** 2
    if fade_out:
        env[-int(fade_out * SR):] = np.linspace(1, 0, int(fade_out * SR)) ** 2
    return x * env


def quiet(secs):
    return np.zeros(int(secs * SR))


SIDE = [quiet(4), music(40), quiet(2.5), music(35, fade_out=6, kind=1), quiet(3), music(30, fade_in=3, kind=2), quiet(12)]
POPS = [(1.5, .25, .5), (45, .02, .3), (82.7, .03, .2)] + [(118 + i * 1.8, .03, .12) for i in range(4)]


class Trim(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def write(self, parts, noise=-56, events=(), rumble=True, name="x (Original).wav"):
        x = np.concatenate(parts)
        t = np.arange(len(x)) / SR
        if noise:
            x = x + RND.normal(0, 10 ** (noise / 20), len(x)) + (0.0126 * np.sin(2 * np.pi * 24 * t) if rumble else 0)
        for at, dur, amp in events:
            k = int(dur * SR)
            x[int(at * SR):int(at * SR) + k] += RND.normal(0, amp, k) * np.exp(-np.linspace(0, 5, k))
        path = os.path.join(self.dir, name)
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.stack([x, x * .9], 1).clip(-1, 1) * 32767).astype("<i2").tobytes())
        return path

    def found(self, *a, **k):
        return trim.pieces(trim.loudness(self.write(*a, **k)))

    def near(self, found, want, by=0.6):
        self.assertEqual(len(found), len(want), found)
        for (a, b), (c, d) in zip(found, want):
            self.assertTrue(c - by <= a <= c + by, (found, want))
            self.assertTrue(d - 1.2 <= b <= d + by, (found, want))

    def test_needle_in_the_air_first(self):
        """In the air it is calmer than in the groove: the noise of the groove is not music, soft music is not noise"""
        def groove(secs):
            x = RND.normal(0, 10 ** (-63 / 20), int(secs * SR))
            for at in np.arange(0.4, secs - 0.2, 0.7):
                x[int(at * SR):int(at * SR) + 200] += RND.normal(0, .02, 200)
            return x
        t = np.arange(3000) / SR
        bump = .4 * np.exp(-t * 60) * np.sin(2 * np.pi * 70 * t)
        side = [quiet(4), bump, groove(6.6), music(60), groove(3), music(60, kind=1), groove(8), bump, quiet(5)]
        for air in (0, -90, -80, -75, -70):
            got = self.found(side, noise=air, rumble=False)
            self.near(got, [(10.7, 70.7), (73.7, 133.7)], 1.2)
            self.assertAlmostEqual(got[0][0], 10.6, delta=0.3)
        t = np.arange(8 * SR) / SR             # a soft steady chord before the band comes in
        soft = 10 ** (-50 / 20) * sum(np.sin(2 * np.pi * f * t) for f in (220, 277.2, 329.6, 880, 1318))
        got = self.found([quiet(4), soft, music(60), quiet(5)], noise=-75, rumble=False)
        self.near(got, [(4, 72)])

    def test_kept_original_is_only_read(self):
        """--cut works on a link: neither sound nor tags may reach the file behind it, whatever is found"""
        from monterra_analog import recorder
        for n, parts in enumerate(([quiet(15)], [quiet(4), music(40), quiet(3), music(35), quiet(5)])):
            path = self.write(parts, name="o%d (Original).wav" % n)
            with open(path, "rb") as f:
                before = f.read()
            for bitrate, end in ((0, "wav"), (192, "mp3")):
                link, target = os.path.join(self.dir, "link.wav"), os.path.join(self.dir, "t%d.%s" % (n, end))
                os.symlink(path, link)
                tracks.join(link, target, bitrate, False, [])
                recorder._tags(target, "Artist", "Album", "", b"", False)
                self.assertFalse(os.path.islink(target))
                recorder._tags(path if not os.path.lexists(link) else link, "", "", "", b"", False)
                if os.path.lexists(link):
                    recorder._tags(link, "Artist", "Album", "", b"", False)
                    os.unlink(link)
            with open(path, "rb") as f:
                self.assertEqual(f.read(), before)

    def test_record_tape_and_digital(self):
        want = [(4, 44), (46.5, 81.5), (84.5, 114.5)]
        self.near(self.found(SIDE, events=POPS), want)
        self.near(self.found(SIDE, noise=-44, rumble=False), want)
        self.near(self.found(SIDE, noise=None), want)

    def test_whole_side(self):
        """In a long recording the gaps are only a small part"""
        parts, want, at = [quiet(3)], [], 3
        for i, secs in enumerate((214, 187, 251, 232, 199)):
            parts += [music(secs, kind=i), quiet(1.8)]
            want.append((at, at + secs))
            at += secs + 1.8
        self.near(self.found(parts + [quiet(3)]), want)

    def test_music_is_left_alone(self):
        self.assertEqual(self.found([music(60)]), [])
        self.assertEqual(self.found([quiet(30)]), [])
        self.near(self.found([quiet(3), music(30), music(20, db=-42, kind=1), music(40), quiet(3)]), [(3, 93)])
        self.near(self.found([quiet(3), music(30), quiet(1), music(40), quiet(3)]), [(3, 74)])
        self.near(self.found([quiet(3), music(8, db=-38), music(40), quiet(3)]), [(3, 51)])
        self.near(self.found([music(30), music(10, db=-42), music(30)]), [(0, 70)])
        sticks = [np.concatenate([music(.06, db=-14), quiet(.5)]) for _i in range(4)]
        self.near(self.found([quiet(3), *sticks, music(40), quiet(3)]), [(3, 45.24)])

    def test_dead_silence_before_the_noise(self):
        for tail in (0, 2):
            path = self.write(SIDE, events=POPS)
            db = [-120.0] * 25 + trim.loudness(path) + [-120.0] * int(tail / trim.STEP)
            self.near([(a - 1.25, b - 1.25) for a, b in trim.pieces(db)], [(4, 44), (46.5, 81.5), (84.5, 114.5)])
        self.near(self.found([quiet(2), music(40), quiet(3)], noise=None), [(2, 42)])
        self.near(self.found([quiet(2), music(30), music(10, db=-42), music(30), quiet(3)], noise=None), [(2, 72)])

    def test_noises_before_and_after(self):
        """Needle and arm are not music, however they sound"""
        body, end = [music(40), quiet(2), music(40, kind=1)], 90
        for lead, events in ((8, [(1.5, .8, .8)]), (8, [(1, 2, .6)]), (8, [(1, .3, .5), (1.8, .4, .5)]),
                             (8, [(.3 + i * .37, .03, .12) for i in range(18)]), (8, [(end + 4, 1, .6)]),
                             (8, [(end + 2 + i * 1.8, .03, .2) for i in range(8)])):
            self.near(self.found([quiet(lead), *body, quiet(20)], events=events), [(8, 48), (50, 90)], 1.1)

    def read(self, path):
        with wave.open(path) as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2)

    def test_one_file(self):
        """Every piece is trimmed on its own, also in one file"""
        for keep in (True, False):
            raw = self.write(SIDE, events=POPS)
            source, db = self.read(raw).copy(), trim.loudness(raw)
            parts = trim.with_room(db, trim.pieces(db), False)
            out = os.path.join(self.dir, "x%s.wav" % keep)
            count, secs, made = tracks.join(raw, out, 0, keep, [])
            self.assertEqual((count, made, os.path.exists(raw)), (3, [out, raw] if keep else [out], keep))
            x = self.read(out)
            self.assertAlmostEqual(len(x) / SR, sum(b - a for a, b in parts), places=2)
            self.assertAlmostEqual(secs, len(x) / SR, places=3)
            at = 0
            for a, b in parts:                 # each begins and ends in silence, in between it is the recording
                length = round((b - a) * SR)
                self.assertLess(abs(x[at:at + 100]).max(), 5)
                self.assertLess(abs(x[at + length - 100:at + length]).max(), 5)
                begin = round(a * SR)
                self.assertTrue((x[at + 5 * SR:at + 20 * SR] == source[begin + 5 * SR:begin + 20 * SR]).all(), "music unchanged")
                at += length

    def test_fades(self):
        """One second each, beside the music where there is room"""
        tone = 0.3 * np.sin(2 * np.pi * 441 * np.arange(25 * SR) / SR)
        for gap, untouched in ((3.0, True), (0.0, False)):
            raw = self.write([quiet(gap), tone, quiet(gap)], noise=None, name="f%s.wav" % gap)
            wav, target = trim.Wav(raw), os.path.join(self.dir, "g%s.wav" % gap)
            part = trim.with_room(trim.loudness(raw), [(max(0, gap - trim.LEAD), min(25 + 2 * gap, gap + 25 + trim.TAIL))], True)
            trim.cut(wav, part, target)
            x = self.read(target)[:, 0] / 32767
            peak = [np.abs(x[int(t * SR):int(t * SR) + 480]).max() for t in (0, .25, .5, .75, 1.02)]
            if untouched:
                self.assertAlmostEqual(len(x) / SR, 27, places=1)
                self.assertEqual(max(peak[:4]), 0)
                self.assertAlmostEqual(peak[4], 0.3, places=2)
            else:
                for got, want in zip(peak, (0, .15, .5, .85, 1)):
                    self.assertAlmostEqual(got / 0.3, want, delta=0.05)
                self.assertLess(np.abs(x[-480:]).max(), 0.001)
                self.assertAlmostEqual(np.abs(x[-SR // 2 - 240:-SR // 2 + 240]).max() / 0.3, 0.5, delta=0.05)

    def test_needle_stays_outside(self):
        db = [-56.0] * 200
        db[60:140] = [-16.0] * 80              # music from 3 to 7 s
        db[45:48] = db[150:153] = [-20.0] * 3  # noises at 2.25 and 7.5 s
        (a, b), = trim.with_room(db, [(2.85, 7.3)], True)
        self.assertAlmostEqual(a, 2.4)
        self.assertAlmostEqual(b, 7.5)
        self.assertEqual(trim.with_room([-56.0] * 200, [(2.85, 7.3)], True, [(True, True)]), [(2.85, 7.3)])

    def test_mp3(self):
        raw, out = self.write(SIDE, events=POPS), os.path.join(self.dir, "x.mp3")
        count, secs, made = tracks.join(raw, out, 320, True, [])
        self.assertEqual((count, made), (3, [out, raw[:-4] + ".mp3"]))
        self.assertFalse(os.path.exists(raw))
        for p, want in ((out, secs), (made[1], 126.5)):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
            self.assertAlmostEqual(float(r.stdout), want, delta=0.2)
        self.assertEqual(len(os.listdir(self.dir)), 2)

    def test_nothing_to_cut(self):
        raw, out = self.write([music(30)]), os.path.join(self.dir, "x.wav")
        self.assertEqual(tracks.join(raw, out, 0, True, [])[::2], (0, [out]))
        self.assertEqual(os.listdir(self.dir), ["x.wav"])

    def test_trouble_keeps_the_recording(self):
        raw, out = self.write(SIDE), os.path.join(self.dir, "x.mp3")
        real = trim.to_mp3

        def broken(_s, target, _b):
            open(target, "w").close()
            raise OSError("disk full")
        trim.to_mp3 = broken
        try:
            with self.assertRaises(OSError):
                tracks.join(raw, out, 320, False, [])
        finally:
            trim.to_mp3 = real
        self.assertEqual(os.listdir(self.dir), [os.path.basename(raw)])

    def test_24_bit(self):
        raw = self.write([quiet(3), music(25), quiet(3)])
        big = os.path.join(self.dir, "big.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-i", raw, "-c:a", "pcm_s24le", "-bitexact", big], check=True)
        out = os.path.join(self.dir, "z.wav")
        self.assertEqual(tracks.join(big, out, 0, False, [])[0], 1)
        self.assertEqual(subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-f", "null", "-"], capture_output=True, text=True).stderr, "")
        self.assertLess(trim.Wav(out).seconds, 27.1)


if __name__ == "__main__":
    unittest.main()
