# Monterra Analog Audio Recorder – looks for the cover on the internet, in the background
# License: GPL-3.0-or-later
# MusicBrainz (which album is meant, which tracks are on it?) and the Cover Art Archive (its picture): free, no account.
# Only the text typed in is sent, never any sound.
import hashlib
import http.client
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

from . import VERSION  # noqa: E402
from .tracks import sheets  # noqa: E402

ALBUMS = "https://musicbrainz.org/ws/2/release-group/"
EDITIONS = "https://musicbrainz.org/ws/2/release"
PAGES = 4                                      # an answer holds 500 tracks at most; that many answers are read
PICTURES = "https://coverartarchive.org/release-group/%s/front-500"
AGENT = "MonterraAnalogAudioRecorder/%s ( https://github.com/planetblogger/Monterra-Analog-Audio-Recorder )" % VERSION
CACHE = os.path.join(GLib.get_user_cache_dir(), "monterra-analog-audio-recorder", "covers")
KEEP = 400                                     # pictures and track lists kept in the cache
LIMIT = 6_000_000                              # bytes of a picture at most
PAUSE = 1.1                                    # MusicBrainz allows one question per second
TRIES = (0, 2, 5)                              # seconds to wait before each try; both services often refuse for a moment
CONNECT, ANSWER = 5, 20                        # seconds to wait for the connection and for an answer
KINDS = (b"\x89PNG", b"\xff\xd8\xff")


class Trouble(Exception):
    """No answer: state is “offline” (nobody reached) or “busy” (reached, but refused or too slow)"""

    def __init__(self, state, reason):
        super().__init__(reason)
        self.state = state


def connect(address, *_more, **_even_more):
    """Like socket.create_connection, but a dead address (often IPv6) costs little time; old IP addresses first"""
    host, port = address
    error = OSError("no address")
    for kind, how, proto, _name, where in sorted(socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM), key=lambda a: a[0] != socket.AF_INET):
        sock = socket.socket(kind, how, proto)
        try:
            sock.settimeout(CONNECT)
            sock.connect(where)
            sock.settimeout(ANSWER)
            return sock
        except OSError as e:
            error = e
            sock.close()
    raise error


class _Line(http.client.HTTPSConnection):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._create_connection = connect


class _Handler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Line, req)


OPENER = urllib.request.build_opener(_Handler())


def picture(data):
    """Pixbuf of the bytes or None"""
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        p = loader.get_pixbuf()
        return p if p and p.get_width() >= 40 and p.get_height() >= 40 else None
    except GLib.Error:
        return None


class CoverSearch:
    def __init__(self, tell, log=None, listed=None):
        """tell(state, bytes): searching, found, none, busy, offline – always in the main thread.
        listed(sheets): the track lists of the album, a little later; see tracks.sheets.
        log(text): every step, for --cover in the terminal"""
        self.tell, self.log, self.listed = tell, log or (lambda _t: None), listed or (lambda _s: None)
        self.number = 0                        # only the newest search may answer
        self.lock = threading.Lock()
        self.last = 0.0
        self.words, self.skip, self.reason = ("", ""), 0, ""

    def search(self, artist, album, skip=0):
        self.number += 1
        self.words, self.skip, self.reason = (artist, album), skip, ""
        self.tell("searching", None)
        threading.Thread(target=self._work, args=(self.number, artist, album, skip), daemon=True).start()

    def other(self):
        """The next match, after the last one from the beginning"""
        self.search(*self.words, self.skip + 1)

    def again(self):
        self.search(*self.words, self.skip)

    def cancel(self):
        self.number += 1

    def _get(self, url, number, slowly=False):
        """The answer, or None when there is nothing at this address. Raises Trouble after several tries"""
        trouble = None
        for wait in TRIES:
            time.sleep(wait)
            if number != self.number:
                raise Trouble("busy", "replaced by a newer search")
            if slowly:
                with self.lock:                # MusicBrainz: one question after the other
                    time.sleep(max(0.0, self.last + PAUSE - time.monotonic()))
                    self.last = time.monotonic()
            begin = time.monotonic()
            try:
                with OPENER.open(urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"}), timeout=ANSWER) as r:
                    data = r.read(LIMIT + 1)
                self.log("%s  %d bytes, %.1f s\n   %s" % (r.status, len(data), time.monotonic() - begin, url))
                return data if len(data) <= LIMIT else None
            except urllib.error.HTTPError as e:
                self.log("HTTP %d, %.1f s\n   %s" % (e.code, time.monotonic() - begin, e.url or url))
                if e.code != 429 and e.code < 500:
                    return None                # 404: no picture; 403: locked – trying again does not help
                trouble = Trouble("busy", "HTTP %d, %s" % (e.code, urllib.parse.urlsplit(url).hostname))
            except (OSError, http.client.HTTPException, ValueError) as e:
                self.log("%r, %.1f s\n   %s" % (e, time.monotonic() - begin, url))
                why = getattr(e, "reason", e)
                reached = isinstance(e, (TimeoutError, http.client.HTTPException, ConnectionResetError)) and not isinstance(e, urllib.error.URLError)
                trouble = Trouble("busy" if reached else "offline", "%s, %s" % (why, urllib.parse.urlsplit(url).hostname))
        raise trouble

    def _albums(self, artist, album, number):
        """Numbers of matching albums, the best first"""
        def quote(s):
            return '"%s"' % s.replace("\\", " ").replace('"', " ")
        exact = " AND ".join(p for p in (artist and "artist:" + quote(artist), album and "releasegroup:" + quote(album)) if p)
        loose = " ".join(quote(w) for w in (artist + " " + album).split())
        for q in (exact, loose):
            data = self._get(ALBUMS + "?" + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": 12}), number, True)
            try:
                hits = [g["id"] for g in json.loads(data or b"{}").get("release-groups", []) if int(g.get("score", 0)) >= 60]
            except (ValueError, KeyError, TypeError, AttributeError):
                hits = []
            self.log("%d matches for %s" % (len(hits), q))
            if hits:
                return hits
        return []

    def _find(self, artist, album, skip, number):
        """Picture number skip of the matches and its album; behind the last one the first again"""
        pictures, trouble, hits = [], None, self._albums(artist, album, number)
        for i in hits:
            try:
                data = self._get(PICTURES % urllib.parse.quote(i), number)
            except Trouble as e:               # one broken picture does not end the search
                trouble = e
                if number != self.number or e.state == "offline":
                    break
                continue
            if data and data.startswith(KINDS):
                pictures.append((data, i))
                if len(pictures) > skip:
                    return data, i
        if pictures:
            self.skip = 0
            return pictures[0]
        if trouble:
            trouble.album = hits[0]
            raise trouble
        return None, hits[0] if hits else None

    def _lists(self, album, number):
        """Track lists of all editions of the album"""
        found, at = [], 0
        for _n in range(PAGES):
            data = self._get(EDITIONS + "?" + urllib.parse.urlencode({"release-group": album, "inc": "recordings media artist-credits",
                                                                      "fmt": "json", "limit": 100, "offset": at}), number, True)
            answer = json.loads(data or b"{}")
            found += answer.get("releases", [])
            at += len(answer.get("releases", []))
            if not answer.get("releases") or at >= int(answer.get("release-count", 0)):
                break
        self.log("%d editions" % len(found))
        return sheets(found)

    def _work(self, number, artist, album, skip):
        state, data, reason, i = "none", None, "", None
        key = hashlib.sha1("\n".join((artist.lower(), album.lower(), str(skip))).encode()).hexdigest()
        file = os.path.join(CACHE, key)
        try:
            with open(file, "rb") as f:
                data = f.read()
        except OSError:
            try:
                data, i = self._find(artist, album, skip, number)
                if data and self.skip == skip:
                    self._keep(file, data)
            except Trouble as e:
                state, reason, i = e.state, str(e), getattr(e, "album", None)
            except Exception as e:             # noqa: BLE001 – never leave “Searching …” standing
                state, reason = "busy", repr(e)
        GLib.idle_add(self._answer, number, "found" if data else state, data, reason)
        lists = []
        try:
            with open(file + ".2.json", encoding="utf-8") as f:
                lists = json.load(f)
        except (OSError, ValueError):
            try:
                if state in ("none", "busy") and (i or data):
                    i = i or self._find(artist, album, skip, number)[1]
                    lists = self._lists(i, number)
                    if lists and (not data or self.skip == skip):
                        self._keep(file + ".2.json", json.dumps(lists, ensure_ascii=False).encode())
            except Exception as e:             # noqa: BLE001 – the cover is there, the list is an extra
                self.log("no track list: %r" % e)
        GLib.idle_add(lambda: number == self.number and self.listed(lists) and False)

    def _answer(self, number, state, data, reason):
        if number == self.number:
            self.reason = reason
            self.tell(state, data)
        return False

    @staticmethod
    def _keep(file, data):
        try:
            os.makedirs(CACHE, exist_ok=True)
            with open(file + ".new", "wb") as f:
                f.write(data)
            os.replace(file + ".new", file)
            old = sorted((os.path.join(CACHE, n) for n in os.listdir(CACHE)), key=os.path.getmtime)[:-KEEP]
            for p in old:
                os.unlink(p)
        except OSError:
            pass


def show(artist, album):
    """--cover ARTIST ALBUM: every step in the terminal"""
    loop, result = GLib.MainLoop(), []

    def listed(lists):
        for s in lists[:3]:
            print("=> " + ("record/tape" if s["analog"] else "other"))
            for t in s["tracks"]:
                print("   %-2s %2d  %5s  %s" % (t[3], t[2], "%d:%02d" % divmod(round(t[1]), 60) if t[1] else "?", t[0]))
        print("=> %d different track lists" % len(lists))
        loop.quit()

    def tell(state, data):
        if state != "searching":
            result.append(state)
            print("=>", state, c.reason or ("%d bytes" % len(data) if data else ""))
    c = CoverSearch(tell, print, listed)
    c.search(artist, album)
    loop.run()
    return result != ["found"]
