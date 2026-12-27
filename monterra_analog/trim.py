# Monterra Analog Audio Recorder – cuts a finished recording: every piece loses the noise before and behind it
# License: GPL-3.0-or-later
# The recording itself is only read. A new file is written; when anything goes wrong the recording is still there.
import cmath
import math
import os
import shutil
import statistics
import struct

import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

STEP = 0.05                                    # seconds per measured value
GAP = 1.5                                      # shorter pauses belong to the music
LONGEST = 6.0                                  # longest gap when the noise is not known for certain
PIECE = 20.0                                   # shorter parts are not taken for a piece of their own
NOTHING = -85                                  # dB, no sound at all, not even noise
CRACKLE = 0.5                                  # needle drop, clicks of the run-out groove: single noises up to this length
HANDLING = 3.0                                 # sounds up to this length before the first piece: needle and arm being moved
STEADY, PEAKS = 1.5, 9.0                       # noise of the groove: at least so many seconds alike, no tones higher than this (dB)
TOGETHER = 1.0                                 # sounds closer than this belong together
ALONE = 0.7                                    # calm on both sides that makes a pop of a record a single one
BELOW = 22                                     # dB a gap must lie below the music
FADES = 8.0                                    # so far a fade-in or fade-out is followed
FADE = 1.0                                     # seconds of fade-in and fade-out of every piece
LEAD, TAIL = 0.15, 0.3                         # seconds that belong to a piece before and behind the music


class Wav:
    """Place and form of the sound in a WAV file"""

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            head = f.read(12)
            if head[:4] != b"RIFF" or head[8:] != b"WAVE":
                raise OSError("not a WAV file")
            end = os.path.getsize(path)
            while True:
                h = f.read(8)
                if len(h) < 8:
                    raise OSError("no sound in the file")
                name, size = h[:4], struct.unpack("<I", h[4:])[0]
                if name == b"fmt ":
                    self.fmt = f.read(size + (size & 1))[:size]          # 24 bit can have a longer description
                    self.channels, self.rate = struct.unpack("<HI", self.fmt[2:8])
                    self.frame, self.bits = struct.unpack("<HH", self.fmt[12:16])
                elif name == b"data":
                    self.start = f.tell()
                    self.frames = min(size, end - self.start) // self.frame
                    return
                else:
                    f.seek(size + (size & 1), os.SEEK_CUR)

    @property
    def seconds(self):
        return self.frames / self.rate


def _run(pipe):
    """Let a pipeline run to its end, as fast as the computer can; gives its level messages"""
    bus = pipe.get_bus()
    pipe.set_state(Gst.State.PLAYING)
    try:
        while True:
            m = bus.timed_pop_filtered(60 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR | Gst.MessageType.ELEMENT)
            if m is None:
                raise OSError("no progress")
            if m.type == Gst.MessageType.ERROR:
                raise OSError(m.parse_error()[0].message)
            if m.type == Gst.MessageType.EOS:
                return
            yield m.get_structure()
    finally:
        pipe.set_state(Gst.State.NULL)


def _pipe(text, **places):
    pipe = Gst.parse_launch(text)
    for name, path in places.items():
        pipe.get_by_name(name).set_property("location", path)
    return pipe


class Loudness(list):
    """dB for every STEP; path = the recording it was measured from, checked = answers of is_noise about it"""
    path = None

    def is_noise(self, a, b):
        if (a, b) not in self.checked:
            self.checked[a, b] = is_noise(self.path, a, b)
        return self.checked[a, b]


def loudness(path):
    """dB of the louder channel for every STEP; without rumble and hum of the drive"""
    pipe = _pipe("filesrc name=src ! wavparse ! audioconvert ! audio/x-raw,format=F32LE ! audiocheblimit mode=high-pass cutoff=80 poles=4 "
                 "! level post-messages=true interval=%d ! fakesink sync=false" % (STEP * Gst.SECOND), src=path)
    db = Loudness(max(-120.0, max(s.get_value("rms"))) for s in _run(pipe) if s and s.get_name() == "level")
    db.path, db.checked = path, {}
    return db


def _fft(x):
    n = len(x)
    if n == 1:
        return x
    a, b = _fft(x[::2]), _fft(x[1::2])
    t = [cmath.exp(-2j * math.pi * k / n) * v for k, v in enumerate(b)]
    return [p + q for p, q in zip(a, t)] + [p - q for p, q in zip(a, t)]


def is_noise(path, a, b):
    """Is there only noise between a and b (seconds)? Even the softest music has tones that stand out of it"""
    wav, size, parts = Wav(path), 1024, 24
    first, room = int(a * wav.rate), int((b - a) * wav.rate) - size
    if room < size or wav.bits not in (16, 24, 32):
        return False
    w, bins = wav.bits // 8, range(int(500 * size / wav.rate), int(6000 * size / wav.rate))
    seen = []
    with open(path, "rb") as f:
        for i in range(parts):
            f.seek(wav.start + (first + room * i // (parts - 1)) * wav.frame)
            data = f.read(size * wav.frame)
            if len(data) < size * wav.frame:
                return False
            x = [int.from_bytes(data[j:j + w], "little", signed=True) * (0.5 - 0.5 * math.cos(2 * math.pi * k / size))
                 for k, j in enumerate(range(0, len(data), wav.frame))]
            y = _fft(x)
            seen.append([20 * math.log10(abs(y[k]) + 1e-3) for k in bins])
    usual = [statistics.median(v) for v in zip(*seen)]           # clicks are only in some of the parts
    return all(v - statistics.median(usual[max(0, i - 8):i + 9]) < PEAKS for i, v in enumerate(usual))


def _runs(flags):
    """[start, end) of every stretch of True"""
    out, begin = [], None
    for i, on in enumerate([*flags, False]):
        if on and begin is None:
            begin = i
        elif not on and begin is not None:
            out.append([begin, i])
            begin = None
    return out


def _alive(db):
    """[a, b) without complete silence at the ends, and whether there was any"""
    a, b = 0, len(db)                          # complete silence at the ends says nothing about the noise of the record
    while a < b and db[a] < NOTHING:
        a += 1
    while b > a and db[b - 1] < NOTHING:
        b -= 1
    return a, b, (a + len(db) - b) * STEP > 0.3


def listen(db):
    """What the recording is like, all places as numbers of measured values: noise and music in dB, sounds (groups) and
    pieces between clear gaps. None = no music"""
    a, b, dead = _alive(db)
    h = _hear(db[a:b], dead, _place(db, a))
    if not h:
        if b - a < 2 / STEP or statistics.median(db[a:b]) < -50:
            return None                        # music without a pause from beginning to end
        return {"noise": -72.0, "music": statistics.median(db[a:b]), "groups": [[a, b]], "pieces": [[a, b]]}
    return {**h, "groups": [[p + a, q + a] for p, q in h["groups"]], "pieces": [[p + a, q + a] for p, q in h["pieces"]]}


def pieces(db):
    """The pieces of music as (start, end) in seconds; [] = no music found or nothing certain"""
    a, b, dead = _alive(db)
    h = _hear(db[a:b], dead, _place(db, a))
    found = _edges(db[a:b], h["pieces"]) if h else []
    if not found and dead and b - a > 2 / STEP and statistics.median(db[a:b]) > -50:
        found = [(0, (b - a) * STEP)]
    return [(s + a * STEP, e + a * STEP) for s, e in found]


def _place(db, a):
    """The recording and where the measured values begin in it"""
    return (db, a * STEP) if getattr(db, "path", None) else None


def _groove(calm, noise, most, place):
    """With the needle in the air it is calmer than in the groove. The noise that lies under the music is that of the groove:
    long even stretches without any tone. calm: median of every half second. Gives its level or None"""
    found, i = [], 0
    while i < len(calm):
        j = i + 1
        while j < len(calm) and abs(calm[j] - statistics.median(calm[i:j])) < 4:
            j += 1
        level = statistics.median(calm[i:j])
        if (j - i) * 0.5 >= STEADY and noise - 3 < level <= most:
            found.append((i, j, level))
        i = j
    if not place:
        return None
    levels = []
    for i, j, level in found[:12] + found[12:][-12:]:            # both ends of a long recording
        if place[0].is_noise(place[1] + i * 0.5, place[1] + j * 0.5):
            levels.append(level)
    return max(levels) if levels else None


def _hear(db, dead, place=None):
    """dead: there was complete silence beside it; place: see _place"""
    n = len(db)
    if n < 2 / STEP:
        return None
    half = int(0.5 / STEP)
    halves = [statistics.median(db[i:i + half]) for i in range(0, n - half + 1, half)]
    calm = sorted(halves)
    noise = max(-72.0, calm[min(4, len(calm) // 50)])       # the calmest 2½ seconds, however long the recording is
    music = sorted(db)[int(n * 0.75)]
    ends = min(statistics.median(db[:half]), statistics.median(db[-half:]))
    if dead and ends > music - 12:             # silence, then music at once: this source has no noise
        noise = -72.0
    groove = _groove(halves, noise, min(music - BELOW, -36), place)
    noise = max(noise, groove or noise)
    sure = ends <= noise + 5                   # the noise was heard alone, before or after the music
    limit = min(noise + 7, music - 12)
    if music < -60 or limit < noise + 2:
        return None

    loud = _runs(v > limit for v in db)
    if groove:                                 # faint crackles of a record, too short and too soft for music
        edge = [[-n, -n], *loud, [2 * n, 2 * n]]
        loud = [g for before, g, after in zip(edge, loud, edge[2:]) if g[1] - g[0] > 2 or max(db[g[0]:g[1]]) > music - 20
                or min(g[0] - before[1], after[0] - g[1]) * STEP < 0.25]
    edge = [[-n, -n], *loud, [2 * n, 2 * n]]   # a pop with calm on both sides must not hide a gap
    loud = [g for before, g, after in zip(edge, loud, edge[2:]) if (g[1] - g[0]) * STEP > 0.16
            or min(g[0] - before[1], after[0] - g[1]) * STEP < ALONE]
    groups = []                                # sounds, close ones joined, single clicks left out
    for a, b in loud:
        if groups and (a - groups[-1][1]) * STEP < TOGETHER:
            groups[-1][1] = b
        else:
            groups.append([a, b])
    groups = [g for g in groups if (g[1] - g[0]) * STEP > CRACKLE]
    groups = _music_begins(db, groups, limit, noise, music)      # and the same from behind for the end
    back = _music_begins(db[::-1], [[n - b, n - a] for a, b in groups[::-1]], limit, noise, music)
    groups = [[n - b, n - a] for a, b in back[::-1]]
    if not groups:
        return None

    def gap(a, b):
        """Even noise well below the music – not a quiet passage"""
        inside = sorted(db[a:b])
        if (b - a) * STEP < GAP or (not sure and (b - a) * STEP > LONGEST):
            return False
        mid, spread = inside[len(inside) // 2], inside[int(len(inside) * 0.8)] - inside[int(len(inside) * 0.1)]
        return mid <= min(music - BELOW, noise + 5, -36) and (spread < 7 or mid < -65)
    found = [list(groups[0])]
    for g in groups[1:]:
        if gap(found[-1][1], g[0]):
            found.append(list(g))
        else:
            found[-1][1] = g[1]
    merged = [found[0]]                        # something short belongs to its neighbour
    for g in found[1:]:
        if (g[1] - g[0]) * STEP < PIECE or (merged[-1][1] - merged[-1][0]) * STEP < PIECE:
            merged[-1][1] = g[1]
        else:
            merged.append(g)

    return {"noise": noise, "music": music, "groups": groups, "pieces": merged}


def _music_begins(db, groups, limit, noise, music):
    """Leave out what is heard before the music: the needle being set down, the arm being moved, a crackling groove"""
    groups, second = [list(g) for g in groups], int(1 / STEP)
    while groups:
        a, b = groups[0]
        loud = sum(v > limit for v in db[a:b]) * STEP
        if len(groups) > 1 and loud < HANDLING and (b - a) * STEP < 4 * HANDLING and statistics.median(db[b:groups[1][0]]) <= noise + 5:
            groups.pop(0)
            continue
        while a < b:                           # single faint crackles – music is denser, a count-in louder
            near = db[a:a + second]
            if sum(v > limit for v in near) >= len(near) / 2 or max(near) > music - 10:
                break
            a += 1
            while a < b and db[a] <= limit:
                a += 1
        if a < b or len(groups) == 1:
            groups[0][0] = a if a < b else groups[0][0]
            break
        groups.pop(0)
    return groups


def borders(db, start, end):
    """Music from start to end (seconds) with its fades, see _edges"""
    a, b, _dead = _alive(db)
    (first, last), = _edges(db[a:b], [[round(start / STEP) - a, round(end / STEP) - a]])
    return first + a * STEP, last + a * STEP


def _edges(db, merged):
    """Beginning and end of every piece in seconds, fades included"""
    n = len(db)
    out, far = [], int(FADES / STEP)
    for i, (a, b) in enumerate(merged):        # follow fades down to the noise beside the piece
        left = merged[i - 1][1] if i else 0
        right = merged[i + 1][0] if i + 1 < len(merged) else n
        before, after = db[left:a], db[b:right]
        first, last = a, b
        if len(before) > 4:
            floor = statistics.median(before) + 2.5
            stop = max(left if not i else (left + a) // 2, a - far)
            while first > stop and statistics.median(db[max(0, first - 4):first + 1]) > floor:
                first -= 1
        if len(after) > 4:
            floor = statistics.median(after) + 2.5
            stop = min(right if i + 1 == len(merged) else (b + right) // 2, b + far)
            while last < stop and statistics.median(db[last:last + 5]) > floor:
                last += 1
        lead, tail = int(LEAD / STEP), int(TAIL / STEP)
        out.append((max(0 if not i else (left + a) // 2, first - lead) * STEP,
                    min(n if i + 1 == len(merged) else (b + right) // 2, last + tail) * STEP))
    return out


def with_room(db, borders, shared, joined=None):
    """Widen the pieces so that the fades lie in the gaps beside the music and not on its first and last notes.
    shared: every piece gets a file of its own, so two may use the same gap. Noises of the needle stay outside;
    where the gap is too short, the rest of the fade lies on the music."""
    out = []
    for i, (a, b) in enumerate(borders):
        left = 0.0 if not i else borders[i - 1][1] if shared else (borders[i - 1][1] + a) / 2
        right = len(db) * STEP if i + 1 == len(borders) else borders[i + 1][0] if shared else (b + borders[i + 1][0]) / 2
        start, end = max(min(left, a), a + LEAD - FADE), min(max(right, b), b - TAIL + FADE)
        before, after = db[round(start / STEP):round(a / STEP)], db[round(b / STEP):round(end / STEP)]
        for n, v in enumerate(before):
            if v > max(-60, statistics.median(before)) + 20:
                start = min(a, (round(max(left, a + LEAD - FADE) / STEP) + n + 1) * STEP)
        for n, v in enumerate(after):
            if v > max(-60, statistics.median(after)) + 20:
                end = b + n * STEP
                break
        glued = joined[i] if joined else (False, False)
        out.append((a if glued[0] else start, b if glued[1] else end))
    return out


def _soft(data, wav, rising):
    """Fade over the whole stretch, gentle at both ends"""
    w = wav.bits // 8
    count, ch = len(data) // w, wav.channels
    total = max(1, count // ch)
    out = bytearray(data)
    for i in range(count):
        k = math.sin((i // ch + 0.5) / total * math.pi / 2) ** 2
        v = int.from_bytes(data[i * w:i * w + w], "little", signed=True)
        out[i * w:i * w + w] = round(v * (k if rising else 1 - k)).to_bytes(w, "little", signed=True)
    return bytes(out)


def cut(wav, parts, target, joined=None):
    """Write parts [(start, end)] of the recording into target, one directly after the other.
    joined [(before, behind)]: the music goes on there, so no fade"""
    rate, size = wav.rate, wav.frame
    places = [(max(0, round(a * rate)), min(wav.frames, round(b * rate))) for a, b in parts]
    with open(wav.path, "rb") as src, open(target, "xb") as out:
        head = 28 + len(wav.fmt)
        out.write(b"\0" * head)
        for (a, b), whole in zip(places, joined or [(False, False)] * len(places)):
            soft_in, soft_out = (0 if glued else min(round(FADE * rate), (b - a) // 2) for glued in whole)
            src.seek(wav.start + a * size)
            out.write(_soft(src.read(soft_in * size), wav, True))
            left = (b - a - soft_in - soft_out) * size
            while left > 0:
                block = src.read(min(left, 1 << 20))
                if not block:
                    raise OSError("the recording ended too early")
                left -= out.write(block)
            out.write(_soft(src.read(soft_out * size), wav, False))
        length = out.tell() - head
        if length & 1:
            out.write(b"\0")
        total = out.tell()
        out.seek(0)
        out.write(b"RIFF" + struct.pack("<I", total - 8) + b"WAVEfmt " + struct.pack("<I", len(wav.fmt)) + wav.fmt
                  + b"data" + struct.pack("<I", length))
        out.flush()
        os.fsync(out.fileno())


def to_mp3(source, target, bitrate):
    for _s in _run(_pipe("filesrc name=src ! wavparse ! audioconvert ! audio/x-raw,format=S16LE ! lamemp3enc target=1 cbr=true bitrate=%d "
                         "! filesink name=out" % bitrate, src=source, out=target)):
        pass
    if not os.path.getsize(target):
        raise OSError("empty file")


def process(raw, target, bitrate, keep, parts, joined=None):
    """All parts into one file. raw: the untouched recording (WAV), target: the file wanted.
    Gives (length in seconds, paths written); without parts nothing is cut"""
    wav = Wav(raw)
    same = not parts
    work = target + ".new.wav"
    made = [target]
    try:
        if not same:
            cut(wav, parts, work, joined)
        source = raw if same else work
        seconds = Wav(source).seconds
        if bitrate:
            to_mp3(source, target, bitrate)
            if keep and not same:
                other = os.path.splitext(raw)[0] + ".mp3"
                to_mp3(raw, other, bitrate)
                made.append(other)
            os.unlink(raw)
        elif same and os.path.islink(raw):     # a stand-in, see again.py: the file behind it stays as it is
            shutil.copyfile(raw, target)
        elif same:
            os.rename(raw, target)
        else:
            os.rename(work, target)
            if keep:
                made.append(raw)
            else:
                os.unlink(raw)
    except BaseException:
        if os.path.exists(raw):                # nothing half finished stays behind, the recording does
            for p in (target, os.path.splitext(raw)[0] + ".mp3"):
                if os.path.exists(p):
                    os.unlink(p)
        raise
    finally:
        if os.path.exists(work):
            os.unlink(work)
    return seconds, made
