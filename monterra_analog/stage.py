# Monterra Analog Audio Recorder – the stage: deck and amplifier, their movement and the mouse
# License: GPL-3.0-or-later
# Still parts are drawn once and copied; per picture only the turning parts and the needles are drawn anew.
# When nothing moves there is no animation at all.
import math
from types import SimpleNamespace

import cairo
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from . import decks, panel  # noqa: E402
from .draw import Layer, Metal  # noqa: E402
from .engine import LEVEL_EVERY  # noqa: E402
from .settings import DEFAULTS, LIMITS  # noqa: E402
from .texts import _  # noqa: E402

W, H = 780, 552                                # drawing units, scaled to the window
DX, DY = 10, 6                                 # place of the deck
PY = DY + decks.H + 10                         # place of the amplifier
FRAME = 1 / 30                                 # seconds between two pictures
SHARPEST = 3.2                                 # pixels per drawing unit at most (about 2500 pixels wide)
PEAK_DB, PEAK_HOLD = -0.5, 1.2


def approach(value, target, step):
    return min(target, value + step) if value < target else max(target, value - step)


class Stage(Gtk.DrawingArea):
    def __init__(self, settings, engine, toggled, changed, record):
        """toggled() = play or stop was pressed, changed() = a value was changed with the mouse"""
        super().__init__(can_focus=True, hexpand=True, vexpand=True, has_tooltip=True)
        self.s, self.engine, self.toggled, self.changed, self.record = settings, engine, toggled, changed, record
        self.set_size_request(500, 354)
        self.dark = False
        self.deck = self.panel = self.still = None
        self.needles = (panel.Needle(), panel.Needle())
        self.over = [0.0, 0.0]                 # seconds the peak lamps still shine
        self.glow = 0.0
        self.seconds = 0.0
        self.st = SimpleNamespace(on=False, signal=False, motor=0.0, arm=0.0, down=0.0, groove=0.0, chosen=(), held=None, rec=False)
        self.cover, self.names = None, ("", "")
        self.tips = self._tips()
        self.single = settings["size_cm"] == "17"              # the record lying on the platter just now
        self.lift = False                      # the arm goes back, because the record is changed
        self.places = {k: 0.0 for k in decks.DECKS}
        self.shown = {}
        self.tick = self.last = self.wait = 0
        self.grip, self.rolled = None, 0.0     # knob held with the mouse; part of a step of the wheel
        self.rebuild = 0
        self.pace, self.effort = FRAME, 0.0    # slower on a weak computer or a huge window
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        for sig, cb in (("draw", self._draw), ("button-press-event", self._press), ("button-release-event", self._release),
                        ("motion-notify-event", self._move), ("scroll-event", self._scroll), ("query-tooltip", self._tip),
                        ("size-allocate", self._sized), ("map", lambda *_a: self.wake()), ("notify::scale-factor", lambda *_a: self.fresh())):
            self.connect(sig, cb)
        self.get_accessible().set_name(_("Playback device with VU meters"))

    # ------------------------------------------------------------ size
    def _fit(self):
        a = self.get_allocation()
        s = min(a.width / W, a.height / H, SHARPEST / self.get_scale_factor())
        return s, round((a.width - W * s) / 2), round((a.height - H * s) / 2)

    def _sized(self, *_a):
        if self.still and abs(self._fit()[0] * self.get_scale_factor() - self.still.scale) > 1e-6:
            if self.rebuild:                   # while the window is pulled the old picture is stretched
                GLib.source_remove(self.rebuild)
            self.rebuild = GLib.timeout_add(140, self._resharpen)

    def _resharpen(self):
        self.rebuild = 0
        self.fresh()
        return False

    def fresh(self):
        """Draw everything anew: other deck, colours or size"""
        self.still = None
        self.queue_draw()

    def look(self, dark):
        if dark != self.dark:
            self.dark = dark
            self.fresh()

    def _build(self):
        k = self._fit()[0] * self.get_scale_factor()
        metal = Metal(self.dark)
        old = self.deck
        self.deck = decks.DECKS[self.s["deck"]](metal, k, self.cover, self.names, self.single, self.s["speed"], self.s["tape"], self.s["reel"])
        if type(old) is type(self.deck):
            self.deck.angle = old.angle
        else:
            self.st.groove, self.st.arm, self.st.down, self.st.motor = self.places[self.s["deck"]], 0.0, 0.0, 0.0
        self.panel = panel.Panel(metal, self.s["light"], k)

        def paint(cr):
            cr.translate(DX, DY)
            self.deck.base(cr)
            cr.translate(0, PY - DY)
            self.panel.base(cr)
        self.still = Layer(W, H, k, paint)

    def album(self, cover, artist, album):
        """Show another cover (cairo surface or None) and names"""
        if (cover, (artist, album)) != (self.cover, self.names):
            self.cover, self.names = cover, (artist, album)
            self.fresh()

    def choose(self, deck):
        if self.deck:
            self.places[next(k for k, c in decks.DECKS.items() if c is type(self.deck))] = self.st.groove
        self.s["deck"] = deck
        self.engine.apply()                    # the noise reduction belongs to the cassette deck
        self.fresh()
        self.wake()

    # ------------------------------------------------------------ sound arrives
    def level(self, rms, peak):
        for i, n in enumerate(self.needles):
            n.set(None if rms is None else rms[min(i, len(rms) - 1)], self.s["vu"])
            if peak is not None and peak[min(i, len(peak) - 1)] > PEAK_DB:
                self.over[i] = PEAK_HOLD
        if self.st.signal and rms is not None:           # counted with the sound, also while nothing is drawn
            self.seconds += LEVEL_EVERY / 1000
            arm, kind = self.s["deck"] == "record", decks.DECKS[self.s["deck"]]
            if not arm or self.st.down == 1:
                self.st.groove += LEVEL_EVERY / 1000 / (kind.side(self.single, self.s["speed"]) if arm else kind.KINDS[self.s["tape" if kind is decks.Cassette else "reel"]][0])
                if self.st.groove >= 1:                  # end of the side: the arm waits for silence, a tape is turned over
                    self.st.groove = 1.0 if arm else 0.0
        self.wake()

    def update(self):
        """State of the engine or a setting changed"""
        self.st.on = self.engine.state == "playing"
        self.st.signal = self.st.on and self.engine.signal
        self.st.chosen = (self.s["speed"], self.s["size_cm"], self.s["tape"], self.s["reel"], "NR " + self.s["nr"].upper())
        self.st.rec = bool(self.engine.rec)
        x, y, r = panel.REC
        self._area((x - 24, y - 24, 48, 48), PY)
        if self.deck:
            self._area(self.deck.key_area(), DY)
            for q in (*self.deck.SWITCHES.values(), self.deck.reset_box()):
                self._area(q, DY)
            self._area((530, 204, 170, 30), DY)
        for x, _y in panel.KNOBS.values():
            self._area((x - 62, 12, 124, 158), PY)
        self.wake()

    # ------------------------------------------------------------ movement
    def wake(self):
        if not self.tick and self.get_mapped():
            self.last = 0
            self.tick = self.add_tick_callback(self._step)

    def _step(self, _w, clock):
        if not self.get_mapped():              # settings page is shown
            self.tick = 0
            return False
        now = clock.get_frame_time() / 1e6
        dt = now - self.last if self.last else 1 / 60
        self.last = now
        self.wait += dt
        if not self.still or self.wait < self.pace - 0.004:
            return True
        dt, self.wait = self.wait, 0.0
        busy = self._deck_step(dt)
        for i, n in enumerate(self.needles):
            if n.step(min(dt, 0.25)):
                busy = True
            if abs(n.x - self.shown.get(i, 9)) * 170 > 0.12:              # moved by a visible bit
                self.shown[i] = n.x
                x, y = panel.FACES[i]
                self._area((x, y, panel.FACE_W, panel.FACE_H), PY, 0)
            lit = self.over[i] > 0
            self.over[i] = max(0.0, self.over[i] - dt)
            busy = busy or lit
            if lit != self.shown.get(("over", i)):
                self.shown["over", i] = lit
                self._area((panel.FACES[i][0] + panel.FACE_W - 24, 145, 38, 32), PY)
        glow = approach(self.glow, 1.0 if self.st.on else 0.0, dt / 0.5)
        if glow != self.glow:
            self.glow, busy = glow, True
            for x, y in panel.FACES:
                self._area((x, y, panel.FACE_W, panel.FACE_H), PY, 0)
        if not busy and not self.st.on:
            self.tick = 0
            return False
        return True

    def _deck_step(self, dt):
        st, moved = self.st, False
        arm = isinstance(self.deck, decks.Turntable)
        want = 1.0 if st.on else 0.0           # like the real devices: play is pressed, so it turns, with music or without
        motor = st.motor + (want - st.motor) * min(1.0, dt / (0.45 if arm else 0.16))
        st.motor = want if abs(want - motor) < 0.004 else motor
        if st.motor:
            self.deck.advance(min(dt, 0.1), st)
            for q in self.deck.turning():
                self._area(q, DY, 1)
            moved = True
        old = (st.arm, st.down)
        if arm:                                # the arm: over the record, then down – and the way back
            if st.signal and not self.lift:
                if st.arm < 1:
                    st.arm = approach(st.arm, 1, dt / 1.8)
                else:
                    st.down = approach(st.down, 1, dt / 0.7)
            elif st.down > 0:
                st.down = approach(st.down, 0, dt / 0.5)
            else:
                st.arm = approach(st.arm, 0, dt / 1.8)
                if st.arm == 0:
                    st.groove, self.lift = 0.0, False
                    if self.single != (self.s["size_cm"] == "17"):           # now the other record is put on
                        self.single = not self.single
                        self.fresh()
        roll = max(0.0, self.seconds % 1 - 0.75) + int(self.seconds)
        if roll != self.shown.get("counter"):
            self.shown["counter"] = roll
            self._area(self.deck.counter_box(), DY)
        if old != (st.arm, st.down) or abs(st.groove - self.shown.get("groove", -1)) > 0.0015:
            self.shown["groove"] = st.groove
            for q in self.deck.slow():
                self._area(q, DY)
            moved = moved or old != (st.arm, st.down)
        return moved

    def _area(self, q, dy, more=3):
        s, ox, oy = self._fit()
        x0, y0 = math.floor(ox + (DX + q[0] - more) * s), math.floor(oy + (dy + q[1] - more) * s)
        x1, y1 = math.ceil(ox + (DX + q[0] + q[2] + more) * s), math.ceil(oy + (dy + q[1] + q[3] + more) * s)
        self.queue_draw_area(x0, y0, x1 - x0, y1 - y0)

    def _draw(self, _w, cr):
        if not self.still:
            self._build()
        begin = GLib.get_monotonic_time()
        s, ox, oy = self._fit()
        cr.translate(ox, oy)
        cr.scale(s, s)
        try:
            dirty = [(r.x, r.y, r.width, r.height) for r in cr.copy_clip_rectangle_list()]
        except cairo.Error:
            dirty = [(0, 0, W, H)]

        def seen(x, y, w, h):
            return any(a < x + w and x < a + c and b < y + h and y < b + d for a, b, c, d in dirty)
        self.still.put(cr, True)
        if seen(0, 0, W, PY):
            cr.save()
            cr.translate(DX, DY)
            self.deck.moving(cr, self.st)
            self.deck.reset(cr, self.st)
            x, y, w, h = self.deck.counter_box()
            if seen(DX + x, DY + y, w, h):
                self.deck.counter(cr, self.seconds)
            cr.restore()
        cr.translate(DX, PY)
        for i, (x, y) in enumerate(panel.FACES):
            if seen(DX + x, PY + y, panel.FACE_W, panel.FACE_H):
                self.panel.meter(cr, i, self.needles[i], self.glow)
            if seen(DX + x + panel.FACE_W - 24, PY + 145, 38, 32):
                self.panel.peak(cr, i, self.over[i] > 0)
        x, y, r = panel.REC
        if seen(DX + x - 24, PY + y - 24, 48, 48):
            self.panel.rec(cr, self.st.rec, self.st.held == "rec")
        for key, (x, y) in panel.KNOBS.items():
            if seen(DX + x - 60, PY + 26, 120, 140):
                lo, hi = LIMITS[key]
                self.panel.knob_at(cr, key, (self.s[key] - lo) / (hi - lo), self.value_text(key))
        self.effort += ((GLib.get_monotonic_time() - begin) / 1e6 - self.effort) * 0.05
        self.pace = FRAME * 1.5 if self.effort > 0.007 else FRAME
        return False

    def value_text(self, key):
        if key == "gain":
            v = self.s["gain"]
            return "%s%g dB" % ("+" if v > 0 else "−" if v < 0 else "", abs(round(v * 2) / 2))
        return _("Mute") if self.s["mute"] else _("%d%%") % round(self.s["volume"])

    # ------------------------------------------------------------ mouse
    @staticmethod
    def _inside(q, x, y):
        return q[0] <= x <= q[0] + q[2] and q[1] <= y <= q[1] + q[3]

    def _at(self, x, y):
        """What is at this place: play, stop, 33, 45, counter, gain, volume or nothing"""
        s, ox, oy = self._fit()
        x, y = (x - ox) / s - DX, (y - oy) / s
        if not self.deck:
            return None
        for key, (kx, ky) in panel.KNOBS.items():
            if math.hypot(x - kx, y - PY - ky) < panel.KNOB_R + 10:
                return key
        if math.hypot(x - panel.REC[0], y - PY - panel.REC[1]) < panel.REC[2] + 3:
            return "rec"
        y -= DY
        spots = {"play": self.deck.PLAY, "stop": self.deck.STOP, "counter": self.deck.counter_box(), **self.deck.SWITCHES}
        if self._inside(self.deck.reset_box(), x, y):
            return "counter"
        for key, q in spots.items():
            if q and self._inside(q, x, y):
                return key
        return None

    def set_value(self, key, value):
        self.s[key] = round(value * 2) / 2 if key in ("gain", "nr_level") else round(value)
        if key == "volume":
            self.s["mute"] = False
        self.engine.apply()
        self.update()
        self.changed()

    def nudge(self, key, steps):
        self.set_value(key, self.s[key] + steps * (0.5 if key == "gain" else 2))

    def _press(self, _w, ev):
        if ev.button != 1:
            return False
        self.grab_focus()
        spot = self._at(ev.x, ev.y)
        if ev.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and spot in panel.KNOBS:
            self.grip = None
            self.set_value(spot, DEFAULTS[spot])
        elif ev.type != Gdk.EventType.BUTTON_PRESS:
            return False
        elif spot in panel.KNOBS:
            self.grip = (spot, ev.x, ev.y, float(self.s[spot]))
        elif spot in ("play", "stop", "rec"):
            self.st.held = spot
            self.update()
        elif spot in ("33", "45"):
            self.s["speed"] = spot
            self.fresh()                       # the number on the label
            self.update()
        elif spot in ("30", "17"):
            self.s["size_cm"] = spot
            self.lift = self.single != (spot == "17")
            self.update()
        elif spot and spot.startswith("NR "):
            if self.engine.noise:
                self.s["nr"] = spot[3:].replace("OFF", "off")
                self.engine.apply()
                self.update()
                self.changed()
        elif spot in decks.Cassette.KINDS or spot in decks.Reels.KINDS:
            key = "tape" if spot in decks.Cassette.KINDS else "reel"
            if spot != self.s[key]:            # another tape, wound to its beginning
                self.s[key], self.st.groove = spot, 0.0
                self.fresh()
            self.update()
        elif spot == "counter":
            self.seconds, self.st.held = 0.0, spot
            self.wake()
        return spot is not None

    def _release(self, _w, ev):
        self.grip = None
        held, self.st.held = self.st.held, None
        if held:
            self.update()
            if held == "counter":
                return False
            if held == "rec":
                if self._at(ev.x, ev.y) == held:
                    self.record()
            elif self._at(ev.x, ev.y) == held:
                both = self.deck.STOP is None
                if both or (held == "play") != self.engine.wanted:
                    self.toggled()
        return False

    def _move(self, _w, ev):
        if self.grip:
            key, x, y, start = self.grip
            lo, hi = LIMITS[key]
            way = ((ev.x - x) - (ev.y - y)) / self._fit()[0]              # up or right = more
            self.set_value(key, start + way * (hi - lo) / 200)
            return True
        win = self.get_window()
        name = "pointer" if self._at(ev.x, ev.y) else None
        if win and name != self.shown.get("cursor"):
            self.shown["cursor"] = name
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), name) if name else None)
        return False

    def _scroll(self, _w, ev):
        key = self._at(ev.x, ev.y)
        if key not in panel.KNOBS:
            return False
        ok, _dx, dy = ev.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(ev.direction, 0)
        self.rolled -= dy
        n = int(self.rolled)
        if n:
            self.rolled -= n
            self.nudge(key, n)
        return True

    def _tips(self):
        """What the keys and knobs say; those that depend on the state are in _tip"""
        nr = _("For cassettes recorded with Dolby %s") if self.engine.noise else None
        return {
            "stop": _("Stop"), "counter": _("Set the counter to zero"), "NR OFF": _("Cassette without noise reduction"),
            **{"NR " + k: nr % k if nr else _("Not available on this computer") for k in "BC"},
            **{k: _("Cassette with 2 × %d minutes – changes only the picture") % (v[0] // 60) for k, v in decks.Cassette.KINDS.items()},
            **{k: _("Reel with %s metres, %d minutes – changes only the picture") % (k, v[0] // 60) for k, v in decks.Reels.KINDS.items()},
            "33": _("33 revolutions per minute – changes only the picture"), "45": _("45 revolutions per minute – changes only the picture"),
            "30": _("Large record, LP or maxi single – changes only the picture"), "17": _("Small record, single – changes only the picture"),
            "gain": _("Input level: drag or turn the mouse wheel, double-click for 0 dB"), "volume": _("Volume: drag or turn the mouse wheel"),
        }

    def _tip(self, _w, x, y, _kb, tip):
        spot, e = self._at(x, y), self.engine
        text = {"play": _("Stop") if e.wanted else _("Play"),
                "rec": _("Stop recording") if e.rec or e.armed else _("Record to a file (R)")}.get(spot) or self.tips.get(spot)
        if text and not self.grip:
            tip.set_text(text)
            return True
        return False
