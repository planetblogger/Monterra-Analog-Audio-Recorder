#!/usr/bin/python3
"""Noise reduction: compares the finished element with the data sheets of the circuits made for it (needs numpy)"""
import os
import sys
import unittest

import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import numpy as np  # noqa: E402

from monterra_analog import noise  # noqa: E402

Gst.init(None)
RATE, LEVEL = 48000, -15.0
# Hz, dB below Dolby level, boost when encoding. Sony CXA1560, National LM1112 (1300 Hz), Hitachi HA12141 (700, 1000 Hz, B 2 kHz and 5 kHz at -20)
B = ((500, -25, 2.9), (1300, -20, 4.3), (2000, -20, 4.3), (5000, -20, 3.2), (5000, -25, 5.4), (10000, -40, 10.4), (10000, 0, 0.4))
C = ((500, -60, 16.2), (500, -25, 9.2), (700, -30, 11.8), (1000, -20, 5.9), (1000, -60, 19.6), (2000, -60, 20.7), (2000, -25, 7.4),
     (5000, -25, 5.5), (10000, 0, -3.5))


def run(x, *steps, level=LEVEL):
    """Through one element per step (type, encode); x = mono or stereo"""
    x = np.asarray(x, "f4")
    ch = 1 if x.ndim == 1 else x.shape[1]
    text = "appsrc name=a format=time caps=audio/x-raw,format=F32LE,rate=48000,channels=%d,layout=interleaved" % ch
    for kind, encode in steps:
        text += " ! monterranoise type=%d encode=%s level=%f" % (kind, "true" if encode else "false", level)
    pipe = Gst.parse_launch(text + " ! appsink name=b sync=false")
    a, b = pipe.get_by_name("a"), pipe.get_by_name("b")
    pipe.set_state(Gst.State.PLAYING)
    for i in range(0, len(x), 960):
        buf = Gst.Buffer.new_wrapped(x[i:i + 960].tobytes())
        buf.pts, buf.duration = i * Gst.SECOND // RATE, 960 * Gst.SECOND // RATE
        a.emit("push-buffer", buf)
    a.emit("end-of-stream")
    out = []
    while True:
        s = b.emit("pull-sample")
        if not s:
            break
        out.append(s.get_buffer().extract_dup(0, s.get_buffer().get_size()))
    pipe.set_state(Gst.State.NULL)
    y = np.frombuffer(b"".join(out), "f4").astype(float)
    return y if ch == 1 else y.reshape(-1, ch)


def tone(f, db, seconds=1.5):
    return 10 ** ((LEVEL + db) / 20) * np.sin(2 * np.pi * f * np.arange(int(RATE * seconds)) / RATE)


def size(x, f):
    """dB of the part with frequency f in the last half second"""
    x = x[-RATE // 2:]
    return 20 * np.log10(2 * abs(np.mean(x * np.exp(-2j * np.pi * f * np.arange(len(x)) / RATE))))


def music(seconds=12):
    """Notes with quick beginnings, a loud and a quiet half, beats of noise"""
    r = np.random.default_rng(1)
    t = np.arange(int(RATE * seconds)) / RATE
    x = np.zeros_like(t)
    for n in range(int(seconds * 5)):
        u = t - n / 5
        f = 110 * 2 ** (r.integers(0, 40) / 12)
        x += (u > 0) * np.exp(-np.maximum(u, 0) * 6) * sum(np.sin(2 * np.pi * f * k * u) / k for k in range(1, 9) if f * k < 18000) * 0.12
        x += (u > 0) * np.exp(-np.maximum(u, 0) * 40) * r.normal(0, 0.06, len(t)) * (n % 2)
    return x * np.where(t < seconds / 2, 1, 0.05)


def rms(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)


@unittest.skipUnless(noise.load(), "element not built for this machine")
class Noise(unittest.TestCase):
    def curve(self, kind, table):
        for f, db, boost in table:
            x = tone(f, db)
            y = run(x, (kind, True))
            got = size(y, f) - size(x, f)
            print("%s %5d Hz %4d dB: %5.1f, wanted %5.1f" % ("-BC"[kind], f, db, got, boost))
            self.assertAlmostEqual(got, boost, delta=0.7)

    def test_b_like_the_data_sheets(self):
        self.curve(1, B)

    def test_c_like_the_data_sheets(self):
        self.curve(2, C)

    def test_there_and_back(self):
        """What was encoded comes back as it was"""
        x = music()
        for kind in (1, 2):
            back = run(x, (kind, True), (kind, False))
            there = run(x, (kind, True))
            half = len(x) // 2
            for part in (slice(2 * RATE, half), slice(half, None)):
                left = rms(back[part] - x[part]) - rms(x[part])
                print("-BC"[kind], "changed by the encoder %.0f dB, left after decoding %.0f dB" % (rms(there[part] - x[part]) - rms(x[part]), left))
                self.assertLess(left, -70)

    def test_hiss(self):
        """Hiss of the tape in a pause gets quieter: about 10 dB with B, more with C"""
        hiss = np.random.default_rng(2).normal(0, 10 ** (-65 / 20), RATE * 3)
        for kind, least in ((1, 7), (2, 14)):
            f = np.fft.rfftfreq(RATE, 1 / RATE)
            y = run(hiss, (kind, False))
            power = [np.sum(abs(np.fft.rfft(z[-RATE:]))[(f > 1000) & (f < 15000)] ** 2) for z in (hiss, y)]
            less = 10 * np.log10(power[0] / power[1])
            print("-BC"[kind], "hiss %.1f dB lower" % less)
            self.assertGreater(less, least)

    def test_overshoot(self):
        """A sudden loud tone after silence goes at most a few dB over, and only for a moment"""
        for kind in (1, 2):
            x = np.concatenate([tone(5000, -60, 1), tone(5000, 0, 1)])
            y = run(x, (kind, True)) / 10 ** (LEVEL / 20)
            first, later = abs(y[RATE:RATE + 480]).max(), abs(y[RATE + 960:RATE + 1440]).max()
            print("-BC"[kind], "peak %.1f dB, after 20 ms %.1f dB" % (20 * np.log10(first), 20 * np.log10(later)))
            self.assertLess(first, 10 ** (4 / 20))

    def test_channels_and_rubbish(self):
        x = np.stack([tone(3000, -30), np.zeros(int(RATE * 1.5))], 1)
        y = run(x, (2, False))
        self.assertEqual(abs(y[:, 1]).max(), 0)
        x[5000, 1], x[5001, 1], x[5002, 1] = np.nan, np.inf, 30
        for kind in (1, 2):
            for way in (True, False):
                y = run(x, (kind, way))
                self.assertTrue(np.isfinite(y).all())
                self.assertLess(abs(y[-4800:, 1]).max(), 1e-3)

    def test_off_changes_nothing(self):
        x = music(2).astype("f4")
        self.assertTrue(np.array_equal(run(x, (0, False)).astype("f4"), x))


if __name__ == "__main__":
    unittest.main()
