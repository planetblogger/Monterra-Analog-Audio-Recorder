# Monterra Analog Audio Recorder – finds the tracks of a recording with the help of the album's track list
# License: GPL-3.0-or-later
# The list says about where a gap must be; the recording says exactly where it is. Quiet passages are no longer
# mistaken for gaps, and tracks that run into each other can still be separated – those places are reported as uncertain.
import os
import re
import statistics

from . import trim
from .trim import STEP, Wav, cut, loudness, to_mp3

DIP = 12                                       # dB below the music around it: may be the end of a track
AROUND = 10                                    # seconds looked at on both sides for that
LENGTH = (2.5, 0.015)                          # lengths may differ by seconds plus a share (speed, other pressing)
FLIP = 240                                     # seconds that turning the record over may take
GUESS, PARTLY, IGNORED = 1.0, 1.2, 0.35        # penalties: place only calculated, last track not complete, clear gap left over
MARGIN, LEFT_OUT = 120, 0.08                   # seconds at both ends in which other sounds may lie, penalty for leaving one out
LAST = 8.0                                     # what is longer at the end is a track that was not played to its end
GOOD = 0.62                                    # worst mean penalty per track that still counts as this album


# ---------------------------------------------------------------- track lists
def _plain(title):
    return re.sub(r"\W+", "", re.sub(r"[(\[].*?[)\]]", "", title).lower()) or title.lower()


def credit(x):
    """Names of the artists; answers to a search have them one level deeper"""
    return "".join((c.get("name") or (c.get("artist") or {}).get("name") or "") + (c.get("joinphrase") or "") for c in x.get("artist-credit") or [] if isinstance(c, dict))


def sheets(releases):
    """Answer of MusicBrainz → different track lists: [{"analog", "discs", "artist", "tracks": [[title, seconds or None, place, side, artist, disc]]}]"""
    out, lengths = [], {}
    for r in releases:
        media = [m for m in r.get("media") or [] if m.get("tracks")]
        for d, m in enumerate(media):
            tracks = []
            for n, t in enumerate(m["tracks"]):
                title = str(t.get("title") or "").strip() or "Track %d" % (n + 1)
                ms = t.get("length") or (t.get("recording") or {}).get("length")
                secs = ms / 1000 if isinstance(ms, (int, float)) and ms > 3000 else None
                side = re.match(r"([A-Z])\s*\d*$", str(t.get("number") or "").strip().upper())
                who = credit(t)
                tracks.append([title, secs, n + 1, side.group(1) if side else "", who if who and who != credit(r) else "", d + 1])
                if secs:
                    lengths.setdefault(_plain(title), []).append(secs)
            analog = bool(re.search(r"vinyl|cassette|tape|reel|shellac", str(m.get("format") or ""), re.I)) or bool(tracks[0][3])
            out.append({"analog": analog, "discs": len(media), "artist": credit(r).strip(), "tracks": tracks})
    found, seen = [], set()
    for s in out:                              # vinyl is often listed without lengths: take them from the other editions
        for t in s["tracks"]:
            t[1] = t[1] or (statistics.median(lengths[_plain(t[0])]) if _plain(t[0]) in lengths else None)
        key = tuple((_plain(t[0]), round((t[1] or 0) / 3), t[3]) for t in s["tracks"])
        if key not in seen:
            seen.add(key)
            found.append(s)
    return sorted(found, key=lambda s: not s["analog"])


# ---------------------------------------------------------------- the recording
def dips(db, heard):
    """Every place that could lie between two tracks: [start, end, how clear 0–1]"""
    n, one = len(db), int(1 / STEP)
    far = AROUND * one
    level = [sorted(db[max(0, i - far):i + far])[int(0.6 * len(db[max(0, i - far):i + far]))] for i in range(0, n, one)]
    low = [v < max(level[i // one] - DIP, heard["noise"] + 4) for i, v in enumerate(db)]
    runs = []
    for a, b in trim._runs(low):               # over single pops
        if runs and (a - runs[-1][1]) * STEP < 0.17:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    out = []
    for a, b in runs:
        if (b - a) * STEP >= 0.25:
            depth = level[min(a // one, len(level) - 1)] - statistics.median(db[a:b])
            out.append([a, b, 0.5 * min(1, max(0, (depth - DIP) / 20)) + 0.5 * min(1, (b - a) * STEP / 1.5)])
    groups = heard["groups"]                   # longer gaps with noises inside, such as turning the record over
    out += [[p[1], q[0], 1.0] for p, q in zip(groups, groups[1:]) if (q[0] - p[1]) * STEP >= trim.GAP]
    return sorted(out)


def _fit(secs, start, end, places, clear, turns):
    """Lay the tracks of these lengths over the recording. Returns (penalty per track, [(gap start, gap end, uncertain)], last one complete)"""
    k, whole = len(secs), end - start
    speed = whole / sum(secs)
    speed = speed if 0.97 < speed < 1.03 else 1.0
    states = [(0.0, start, ())]
    for m, want in enumerate(secs[:-1]):
        tol, best = LENGTH[0] + LENGTH[1] * want, {}
        for cost, at, path in states:
            aim = at + want * speed
            if aim > end + tol:
                continue
            for a, b, sure in places:
                if b < aim - tol - 1 or b <= at + 1:
                    continue
                if a > aim + tol + 1:
                    break
                off = max(0.0, a - 1 - aim, aim - b - 1)
                if off > tol or (b - a > 30 and not turns[m]):
                    continue
                c = cost + 0.8 * off / tol + 0.3 * (1 - sure)
                if b not in best or c < best[b][0]:
                    best[b] = (c, b, path + ((a, b, False),))
            if aim < end:
                key, c = round(aim, 1), cost + GUESS
                if key not in best or c < best[key][0]:
                    best[key] = (c, aim, path + ((aim, aim, True),))
        states = sorted(best.values(), key=lambda s: s[0])[:60]
    result = None
    for cost, at, path in states:
        want = secs[-1] * speed
        tol = LENGTH[0] + 2 + LENGTH[1] * want
        off, whole_track = end - at - want, True
        if off > tol or end - at < 5:
            continue
        used = [(a, b) for a, b, guess in path if not guess]
        ignored = sum(all(b <= p or a >= q for p, q in used) for a, b in clear)
        if ignored and (len(used) < k - 1 or ignored > len(used) - 2):
            continue                           # clear gaps the list knows nothing about: another record
        if off < -tol:
            if len(used) < max(3, k - 1):
                continue
            cost, whole_track = cost + PARTLY, False
        else:
            cost += 0.8 * abs(off) / tol
        cost += IGNORED * ignored
        if result is None or cost / k < result[0]:
            result = (cost / k, path, whole_track)
    if not result:
        return None
    guessed = sum(g[2] for g in result[1])
    if guessed and guessed > k / 3 and abs(whole - sum(secs)) > 2 + 0.01 * whole:
        return None                            # hardly any gap seen: only believed when the whole length is right
    if k == 1 and abs(whole - secs[0]) > 2 + 0.015 * secs[0]:
        return None
    return result


def _rims(groups, most):
    """Places where the music may begin: every sound, as long as at most that many seconds of others are left out before it"""
    out, short = [], 0.0
    for a, b in groups:
        out.append(a)
        short += b - a
        if short > most or a > groups[0][0] + MARGIN:
            break
    return out[:6]


def match(db, lists):
    """Which tracks are these? None or (list, first, last + 1, gaps as in _fit, last one complete, start, end of the music)"""
    heard = trim.listen(db)
    if not heard:
        return None
    groups = [(a * STEP, b * STEP) for a, b in heard["groups"]]
    places = [(a * STEP, b * STEP, c) for a, b, c in dips(db, heard)]
    clear = [(p[1] * STEP, q[0] * STEP) for p, q in zip(heard["pieces"], heard["pieces"][1:])]
    # longer noises or talking may come before and after the music: the lengths of the tracks tell where it begins
    starts, ends = _rims(groups, trim.PIECE), [-e for e in _rims([(-b, -a) for a, b in groups[::-1]], LAST)]
    best = None
    for n, start in enumerate(starts):
        for m, end in enumerate(ends):
            if end - start < 10:
                continue
            got = _best(lists, start, end, [p for p in places if p[0] > start + 1 and p[1] < end - 1],
                        [c for c in clear if c[0] > start and c[1] < end])
            if got and (best is None or got[0] + LEFT_OUT * (n + m) < best[0]):
                best = (got[0] + LEFT_OUT * (n + m), *got[1:], start, end)
    return best[1:] if best else None


def _best(lists, start, end, places, clear):
    """The list and tracks that fit best between start and end: (penalty, list, first, last + 1, gaps, last one complete)"""
    best, whole = None, end - start
    for s in lists:
        t = s["tracks"]
        if any(x[1] is None for x in t):
            continue
        for i in range(len(t)):
            total = 0.0
            for j in range(i + 1, len(t) + 1):
                before, total = total, total + t[j - 1][1]
                turns = [x[3] != y[3] for x, y in zip(t[i:j], t[i + 1:j])]
                if before * 0.96 - 5 > whole:
                    break
                if whole > total * 1.04 + 8 * (j - i) + FLIP * sum(turns):
                    continue
                fit = _fit([x[1] for x in t[i:j]], start, end, places, clear, turns)
                if not fit:
                    continue
                rim = (i == 0 or t[i - 1][3] != t[i][3]) + (j == len(t) or t[j][3] != t[j - 1][3])
                score = fit[0] - 0.08 * rim - 0.03 * s["analog"] - 0.004 * (j - i)
                guesses = sum(g[2] for g in fit[1])
                if score > GOOD - (0 if rim == 2 else 0.2) and not (rim == 2 and guesses and score < 1.05 and fit[2]):
                    continue
                if best is None or score < best[0]:
                    best = (score, s, i, j, fit[1], fit[2])
    return best


def _settle(db, a, b):
    """Inside a gap: where has the first track faded away, where does the next one begin to rise?"""
    p, q = round(a / STEP), round(b / STEP)
    inside = sorted(db[p:q])
    if len(inside) < 5:
        return (a + b) / 2, (a + b) / 2
    floor = inside[int(len(inside) * 0.15)] + 2.5
    e, s = p, q
    while e < q and statistics.median(db[e:e + 5]) > floor:
        e += 1
    while s > e and statistics.median(db[max(0, s - 4):s + 1]) > floor:
        s -= 1
    mid = (e + s) / 2
    return min(mid, e + trim.TAIL / STEP) * STEP, max(mid, s - trim.LEAD / STEP) * STEP


def _calmest(db, at):
    """The quietest moment close to a calculated place"""
    i, far, w = round(at / STEP), int(2 / STEP), int(0.2 / STEP)
    near = range(max(0, i - far), min(len(db) - w, i + far))
    return (min(near, key=lambda j: sum(db[j:j + w]) + abs(j - i) * 0.02 * w) + w / 2) * STEP if near else at


def plan(db, lists):
    """Tracks of the recording: ([{start, end, joined: (left, right), title, artist, place, disc}], names of uncertain places, from the list?)"""
    found = match(db, lists) if lists else None
    if found:
        s, i, j, gaps, complete, start, end = found
        first, last = trim.borders(db, start, end)
        cuts, doubt = [], []
        for n, (a, b, guess) in enumerate(gaps):
            if guess:
                at = _calmest(db, a)
                cuts.append((at, at))
                doubt.append(s["tracks"][i + n][0])
            else:
                cuts.append(_settle(db, a, b))
        begin, stop = [first] + [c[1] for c in cuts], [c[0] for c in cuts] + [last]
        if not complete:
            doubt.append(s["tracks"][j - 1][0])
        return ([{"start": a, "end": b, "joined": (n > 0 and gaps[n - 1][2], n < len(gaps) and gaps[n][2]), "title": t[0], "artist": t[4],
                  "place": t[2], "disc": t[5] if s["discs"] > 1 else 0} for n, (a, b, t) in enumerate(zip(begin, stop, s["tracks"][i:j]))],
                doubt, True)
    outer = trim.pieces(db)
    names = _by_number(len(outer), lists)
    return ([{"start": a, "end": b, "joined": (False, False), "title": names[n][0] if names else "", "artist": names[n][4] if names else "",
              "place": names[n][2] if names else n + 1, "disc": 0} for n, (a, b) in enumerate(outer)], [], bool(names))


def _by_number(count, lists):
    """Without any lengths: a side with exactly as many tracks as were heard – if there is only one such side"""
    fitting = {}
    for s in lists or []:
        if s["analog"] and all(t[1] is None for t in s["tracks"]):
            for side in {(t[5], t[3]) for t in s["tracks"]}:
                t = [x for x in s["tracks"] if (x[5], x[3]) == side]
                if len(t) == count > 1:
                    fitting[tuple(_plain(x[0]) for x in t)] = t
    return next(iter(fitting.values())) if len(fitting) == 1 else None


# ---------------------------------------------------------------- files
def join(raw, target, bitrate, keep, lists):
    """Trim every track, but leave them all in one file. Gives (number of tracks, seconds, paths written); 0 = nothing to cut"""
    db = loudness(raw)
    found = plan(db, lists)[0]
    joined = [t["joined"] for t in found]
    return (len(found), *trim.process(raw, target, bitrate, keep, trim.with_room(db, [(t["start"], t["end"]) for t in found], False, joined), joined))


def split(raw, clean, base, album, title, ending, bitrate, keep, lists, place=None):
    """Write every track into a file of its own. clean(text) makes a file name, base: name with date, album: “artist – album” or "".
    place: folder for the result, without it that of the recording.
    Gives None when there is nothing to separate, else (tracks with their path, uncertain places, from the list?, other files written)"""
    db = loudness(raw)
    found, doubt, known = plan(db, lists)
    if not found or (len(found) == 1 and not known):
        return None
    for t, (a, b) in zip(found, trim.with_room(db, [(t["start"], t["end"]) for t in found], True, [t["joined"] for t in found])):
        t["start"], t["end"] = a, b
    wav, place = Wav(raw), place or os.path.dirname(raw)
    for t in found:
        t["title"] = t["title"] or "%s %d" % (title or "Track", t["place"])
        t["name"] = clean(("%d-" % t["disc"] if t["disc"] else "") + "%02d – %s" % (t["place"], t["title"])) + "." + ending
    folder = os.path.join(place, clean(album) if album and known else base)
    if any(os.path.lexists(os.path.join(folder, t["name"])) for t in found):
        folder = os.path.join(place, base)     # this side was recorded before: keep both
        n = 2
        while os.path.lexists(folder):
            folder, n = os.path.join(place, "%s (%d)" % (base, n)), n + 1
    fresh = not os.path.isdir(folder)
    os.makedirs(folder, exist_ok=True)
    made, more, work = [], [], os.path.join(folder, ".track.new.wav")
    try:
        for t in found:
            t["path"] = os.path.join(folder, t["name"])
            target = work if bitrate else t["path"]
            if not bitrate:
                made.append(target)
            cut(wav, [(t["start"], t["end"])], target, [t["joined"]])
            if bitrate:
                made.append(t["path"])
                to_mp3(work, t["path"], bitrate)
                os.unlink(work)
        if keep and bitrate:
            other = os.path.splitext(raw)[0] + ".mp3"
            made.append(other)
            to_mp3(raw, other, bitrate)
            more = [other]
        elif keep:
            more = [raw]
        if bitrate or not keep:
            os.unlink(raw)
    except BaseException:
        for p in made + [work]:                # only what was written just now; the recording is still there
            if os.path.exists(p):
                os.unlink(p)
        if fresh and not os.listdir(folder):
            os.rmdir(folder)
        raise
    return found, doubt, known, more
