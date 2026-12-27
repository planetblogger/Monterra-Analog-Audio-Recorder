# Monterra Analog Audio Recorder – the amplifier: two VU meters and two knobs
# License: GPL-3.0-or-later
import math
import random

import cairo

from .draw import (Layer, brushed, circle, color, conic, lamp, lgrad, mix, rgb, rgrad, rrect, screw, shadow, shine, text, vgrad)

W, H = 760, 178
FACE_W, FACE_H = 214, 126
FACES = ((144, 20), (402, 20))
REC = (380, 78, 10.5)                          # recording key: middle, radius
KNOBS = {"gain": (79, 87), "volume": (681, 87)}
KNOB_R = 37
SWEEP = math.radians(135)                      # a knob turns this far to each side
SWING = math.radians(42)                       # so does a needle
PIVOT, REACH = 24, 113                         # needle axis below the face, radius of the scale
TOP = 10 ** (3 / 20)                           # +3 VU = end of the scale

LIGHTS = {                                     # face: centre, edge; scale, red part, needle
    "warm": ("#fff6dc", "#eec981", "#2c251b", "#c8321e", "#1c1712"),
    "cool": ("#eef9ff", "#92cdf0", "#152636", "#d0342c", "#10202e"),
    "night": ("#20242b", "#0c0e12", "#e8edf5", "#ff5a4a", "#ff8a3c"),
}


class Needle:
    """Moves like a real VU meter: 99 % after 0.3 s, then 1–1.5 % too far"""
    DAMP = 0.81
    SPEED = 13.6                               # own frequency in rad/s, checked by tests/test_sound.py

    def __init__(self):
        self.x = self.v = self.target = 0.0

    def set(self, db, ref):
        """db = RMS of the last moment; a sine tone with its peak at ref dBFS shows 0 VU"""
        self.target = 0.0 if db is None else min(1.6, 10 ** ((db + 3.01 - ref) / 20) / TOP)

    def step(self, dt):
        """True while it moves"""
        n = max(1, math.ceil(dt / 0.004))
        h, old = dt / n, self.x
        for _i in range(n):
            self.v += h * (self.SPEED ** 2 * (self.target - self.x) - 2 * self.DAMP * self.SPEED * self.v)
            self.x += h * self.v
            if self.x > 1.07:                  # the stops at both ends
                self.x, self.v = 1.07, -0.2 * self.v
            elif self.x < -0.01:
                self.x, self.v = -0.01, 0.0
        if abs(self.v) < 0.002 and abs(self.target - self.x) < 0.0005:
            self.x, self.v = self.target, 0.0
        return self.x != old

    @property
    def angle(self):
        return -SWING + 2 * SWING * self.x


def at(db):
    return -SWING + 2 * SWING * 10 ** (db / 20) / TOP


class Panel:
    def __init__(self, metal, light, scale):
        self.metal, self.light = metal, LIGHTS.get(light, LIGHTS["warm"])
        self.night = light == "night"
        self.face = Layer(FACE_W, FACE_H, scale, self._face)
        self.cover = Layer(FACE_W, FACE_H, scale, self._cover)
        self.knob = Layer(120, 120, scale, self._knob, -60, -60)

    # ------------------------------------------------------------ drawn once
    def base(self, cr):
        m = self.metal
        housing(cr, m, W, H, seed=11)
        for x, y in FACES:
            shadow(cr, lambda c, x=x, y=y: rrect(c, x, y, FACE_W, FACE_H, 9), 2.5, 0.3, dy=0)
            m.well(cr, x - 5, y - 5, FACE_W + 10, FACE_H + 10, 13)
            cr.set_source(vgrad(y - 5, y + FACE_H + 5, (0, "#0b0b0d"), (1, "#2a2b2f")))
            rrect(cr, x - 5, y - 5, FACE_W + 10, FACE_H + 10, 13)
            cr.fill()
        for (x, _y), name in zip(FACES, ("LEFT", "RIGHT")):
            text(cr, name, x, 163.5, 9, m.ink, 0.75, 700, 0.16, 0)
            text(cr, "PEAK", x + FACE_W - 14, 163.5, 9, m.ink, 0.75, 700, 0.16, 1)
        text(cr, "REC", REC[0], REC[1] + 21, 7.6, m.ink, 0.8, 700, 0.12)
        for key, name in (("gain", "INPUT"), ("volume", "VOLUME")):
            x, y = KNOBS[key]
            text(cr, name, x, 25, 9.5, m.ink, 0.8, 700, 0.18)
            for i in range(11):
                a = -SWEEP + 2 * SWEEP * i / 10
                big = i in (0, 5, 10)
                cr.set_line_width(1.6 if big else 1)
                color(cr, m.ink, 0.8 if big else 0.45)
                for r, go in ((KNOB_R + 7, cr.move_to), (KNOB_R + (13 if big else 11), cr.line_to)):
                    go(x + r * math.sin(a), y - r * math.cos(a))
                cr.stroke()

    def _face(self, cr):
        mid, edge, ink, red, _n = self.light
        cx, py = FACE_W / 2, FACE_H + PIVOT
        rrect(cr, 0, 0, FACE_W, FACE_H, 8)
        cr.clip()
        cr.set_source(rgrad(cx, FACE_H * 1.02, 8, FACE_W * 0.72, (0, mid), (0.45, mix(rgb(mid), rgb(edge), 0.35)), (1, edge)))
        cr.paint()
        cr.set_source(vgrad(0, FACE_H, (0, "#000", 0.16), (0.25, "#000", 0), (1, "#000", 0)))
        cr.paint()

        def arc(r, a, b, w, c, alpha=1.0):
            color(cr, c, alpha)
            cr.set_line_width(w)
            cr.new_path()
            cr.arc(cx, py, r, a - math.pi / 2, b - math.pi / 2)
            cr.stroke()

        def tick(a, r0, r1, w, c):
            color(cr, c)
            cr.set_line_width(w)
            cr.move_to(cx + r0 * math.sin(a), py - r0 * math.cos(a))
            cr.line_to(cx + r1 * math.sin(a), py - r1 * math.cos(a))
            cr.stroke()

        def word(s, a, r, size, c, alpha=1.0, weight=600):
            cr.save()
            cr.translate(cx + r * math.sin(a), py - r * math.cos(a))
            cr.rotate(a * 0.85)
            text(cr, s, 0, 0, size, c, alpha, weight)
            cr.restore()
        arc(REACH, at(-60), at(0), 1.3, ink)
        arc(REACH + 2.2, at(0), at(3), 5.6, red)
        for db in (-20, -10, -7, -5, -4, -3, -2, -1, 0, 1, 2, 3):
            c = red if db >= 0 else ink
            tick(at(db), REACH - 0.5, REACH + (8 if db != -4 else 5), 1.5, c)
            if db != -4:
                word(str(abs(db)), at(db), REACH + 14.5, 9.2, c, 1, 700)
        for i in range(0, 101, 5):             # lower scale: per cent of 0 VU
            a = -SWING + 2 * SWING * i / 100 / TOP
            tick(a, REACH - 7, REACH - (12 if i % 20 == 0 else 10), 0.9, ink)
            if i % 20 == 0:
                word(str(i), a, REACH - 17.5, 6.2, ink, 0.8, 500)
        arc(REACH - 7, -SWING, -SWING + 2 * SWING / TOP, 0.7, ink, 0.7)
        text(cr, "–", 15, 25, 13, ink, 0.9, 700)
        text(cr, "+", FACE_W - 15, 25, 13, red, 1, 700)
        text(cr, "VU", cx, 79, 21, ink, 0.92, 700, 0.04)

    def _cover(self, cr):
        """What lies over the needle: the lower screen, the frame shadow and the glass"""
        w, h = FACE_W, FACE_H
        rrect(cr, 0, 0, w, h, 8)
        cr.clip()

        def screen(c):
            c.move_to(-4, h + 4)
            c.line_to(-4, h - 15)
            c.curve_to(w * 0.30, h - 15, w * 0.36, h - 25, w / 2, h - 25)
            c.curve_to(w * 0.64, h - 25, w * 0.70, h - 15, w + 4, h - 15)
            c.line_to(w + 4, h + 4)
            c.close_path()
        shadow(cr, screen, 4, 0.45, dy=-1)
        cr.set_source(vgrad(h - 25, h, (0, "#3a3b40"), (0.35, "#1d1e21"), (1, "#101113")))
        screen(cr)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.25)
        cr.set_line_width(0.8)
        screen(cr)
        cr.stroke()
        text(cr, "MONTERRA", w / 2, h - 9.5, 7, "#d9dbe0", 0.85, 700, 0.3)
        cr.set_line_width(5)                   # shadow of the frame on the face
        for i, a in enumerate((0.20, 0.10, 0.05)):
            cr.set_source(vgrad(0, h, (0, "#000", a * 1.6), (0.5, "#000", a * 0.6), (1, "#000", 0)))
            rrect(cr, i * 2, i * 2, w - i * 4, h - i * 4, 8)
            cr.stroke()
        cr.move_to(0, 0)                       # reflection on the glass
        cr.line_to(w * 0.60, 0)
        cr.curve_to(w * 0.50, h * 0.35, w * 0.22, h * 0.62, 0, h * 0.72)
        cr.close_path()
        cr.set_source(lgrad(0, 0, w * 0.42, h * 0.6, (0, "#fff", 0.10 if self.night else 0.34), (1, "#fff", 0.02 if self.night else 0.05)))
        cr.fill()

    def _knob(self, cr):
        m, r = self.metal, KNOB_R
        shadow(cr, lambda c: circle(c, 0, 0, r - 3), 11, 0.5, dy=7)
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, 0, 0.6, r + 1.6)
        cr.fill()
        cr.set_source(vgrad(-r, r, (0, mix(m.knob_hi, (0, 0, 0), 0.08)), (0.5, m.mid), (1, mix(m.knob_lo, (0, 0, 0), 0.35))))
        circle(cr, 0, 0, r)
        cr.fill()
        for i in range(90):                    # knurled edge
            a = math.tau * i / 90
            up = 0.5 - 0.5 * math.sin(a)
            cr.set_line_width(1.1)
            cr.set_source_rgba(0, 0, 0, 0.42)
            cr.move_to((r - 5) * math.cos(a), (r - 5) * math.sin(a))
            cr.line_to((r - 0.6) * math.cos(a), (r - 0.6) * math.sin(a))
            cr.stroke()
            cr.set_source_rgba(1, 1, 1, 0.45 * up)
            a += math.tau / 220
            cr.move_to((r - 5) * math.cos(a), (r - 5) * math.sin(a))
            cr.line_to((r - 0.6) * math.cos(a), (r - 0.6) * math.sin(a))
            cr.stroke()
        q = r - 5.5
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, 0, 0, q + 0.9)
        cr.fill()
        conic(cr, 0, 0, q, shine(m.knob_hi, m.knob_lo, 1, 2, 0.10), math.radians(-62))
        cr.save()
        circle(cr, 0, 0, q)
        cr.clip()
        rr = 1.0
        while rr < q:                          # turned face
            cr.set_source_rgba(0, 0, 0, 0.035)
            cr.set_line_width(0.4)
            cr.arc(0, 0, rr, 0, math.tau)
            cr.stroke()
            rr += 1.0
        cr.set_source(vgrad(-q, q, (0, "#fff", 0.35 if not m.dark else 0.15), (0.4, "#fff", 0), (1, "#000", 0.12)))
        cr.paint()
        cr.restore()
        cr.set_line_width(0.9)
        cr.set_source(vgrad(-q, q, (0, "#fff", 0.9 if not m.dark else 0.5), (1, "#fff", 0.05)))
        circle(cr, 0, 0, q - 0.4)
        cr.stroke()

    # ------------------------------------------------------------ drawn while playing
    def meter(self, cr, i, needle, glow):
        """glow 0–1: light behind the face; the caller has set the clip"""
        x, y = FACES[i]
        cr.save()
        cr.translate(x, y)
        self.face.put(cr, True)
        rrect(cr, 0, 0, FACE_W, FACE_H, 8)
        cr.clip()
        if glow < 1:                           # lamp off: the face is only seen by the light of the room
            cr.set_source_rgba(0.10, 0.10, 0.12, 0.52 * (1 - glow) * (0.5 if self.night else 1))
            cr.paint()
        cx, py = FACE_W / 2, FACE_H + PIVOT
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        a = needle.angle
        for dx, dy, w, c, al in ((2.6, 3.2, 2.4, "#000", 0.18), (0, 0, 1.5, self.light[4], 1)):
            color(cr, c if al == 1 else (0, 0, 0), al)
            cr.set_line_width(w)
            cr.move_to(cx + dx + 20 * math.sin(a), py + dy - 20 * math.cos(a))
            cr.line_to(cx + dx + (REACH + 5) * math.sin(a), py + dy - (REACH + 5) * math.cos(a))
            cr.stroke()
        self.cover.put(cr, True)
        cr.restore()

    def peak(self, cr, i, on):
        lamp(cr, FACES[i][0] + FACE_W - 5, 163.5, 3.4, "#ff3b30", on)

    def rec(self, cr, on, held):
        x, y, r = REC
        if on:
            cr.set_source(rgrad(x, y, r * 0.6, r * 2.1, (0, "#ff3b30", 0.6), (1, "#ff3b30", 0)))
            circle(cr, x, y, r * 2.1)
            cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.5)
        circle(cr, x, y + 0.7, r + 1.2)
        cr.fill()
        hi, lo = ("#ff8d84", "#e01f14") if on else ("#c9534b", "#7d1812")
        if held:
            hi = lo
        cr.set_source(vgrad(y - r, y + r, (0, hi), (1, lo)))
        circle(cr, x, y, r)
        cr.fill()
        cr.set_line_width(0.9)
        cr.set_source(vgrad(y - r, y + r, (0, "#fff", 0.65), (0.5, "#fff", 0.05), (1, "#000", 0.2)))
        circle(cr, x, y, r - 0.6)
        cr.stroke()

    def knob_at(self, cr, key, part, value):
        x, y = KNOBS[key]
        cr.save()
        cr.translate(x, y)
        self.knob.put(cr, True)
        a = -SWEEP + 2 * SWEEP * part
        cr.rotate(a)
        ink = "#ffffff" if self.metal.dark else "#23252a"
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(3)
        color(cr, "#000000" if self.metal.dark else "#ffffff", 0.35)
        cr.move_to(0, -KNOB_R + 9)
        cr.line_to(0, -KNOB_R + 20)
        cr.stroke()
        cr.set_line_width(2.2)
        color(cr, ink, 0.95)
        cr.move_to(0, -KNOB_R + 9)
        cr.line_to(0, -KNOB_R + 20)
        cr.stroke()
        cr.restore()
        text(cr, value, x, 157, 11.5, self.metal.ink, 0.95, 700)


def housing(cr, metal, w, h, seed):
    """Brushed front between two walnut cheeks – the same for every unit"""
    shadow(cr, lambda c: rrect(c, 7, 6, w - 14, h - 11, 10), 11, 0.30)
    for x, s in ((0, 1), (w - 15, 2)):
        cr.save()
        rrect(cr, x, 0, 15, h, 4.5)
        cr.clip()
        walnut(cr, x, 0, 15, h, s, metal.dark)
        cr.restore()
        cr.set_line_width(1)
        cr.set_source(vgrad(0, h, (0, "#fff", 0.4), (0.1, "#fff", 0.08), (0.9, "#000", 0.1), (1, "#000", 0.5)))
        rrect(cr, x + 0.5, 0.5, 14, h - 1, 4)
        cr.stroke()
    x, y, pw, ph = 15, 1.5, w - 30, h - 3
    cr.save()
    rrect(cr, x, y, pw, ph, 2.5)
    cr.clip()
    cr.set_source(vgrad(y, y + ph, (0, metal.top), (0.45, metal.mid), (1, metal.low)))
    cr.paint()
    k = 0.4 if metal.dark else 1
    cr.set_source(lgrad(x, 0, x + pw, ph * 0.4, (0, "#fff", 0), (0.25, "#fff", 0.42 * k * 0.6), (0.45, "#fff", 0), (0.72, "#fff", 0.34 * k * 0.6),
                        (1, "#000", 0.06)))
    cr.paint()
    brushed(cr, x, y, pw, ph, metal.lines, seed)
    for a, b in ((x, x + 7), (x + pw, x + pw - 7)):         # shadow of the cheeks
        cr.set_source(lgrad(a, 0, b, 0, (0, "#000", 0.32), (1, "#000", 0)))
        cr.paint()
    cr.restore()
    cr.set_line_width(1)
    cr.set_source_rgba(1, 1, 1, 0.3 if metal.dark else 0.95)
    cr.move_to(x + 1, y + 0.5)
    cr.line_to(x + pw - 1, y + 0.5)
    cr.stroke()
    cr.set_source_rgba(0, 0, 0, 0.4)
    cr.move_to(x + 1, y + ph - 0.5)
    cr.line_to(x + pw - 1, y + ph - 0.5)
    cr.stroke()
    for n, (sx, sy) in enumerate(((29, 14), (w - 29, 14), (29, h - 14), (w - 29, h - 14))):
        screw(cr, sx, sy, 3.6, 0.5 + n * 0.9, metal.dark)


def walnut(cr, x, y, w, h, seed, dark):
    rnd = random.Random(seed)
    k = 0.72 if dark else 1.0
    c = [tuple(v * k for v in rgb(q)) for q in ("#8a5532", "#6f4024", "#7c4a2a", "#5a331c")]
    cr.set_source(lgrad(x, 0, x + w, 0, (0, c[1]), (0.35, c[0]), (0.7, c[2]), (1, c[3])))
    cr.paint()
    for _i in range(26):                       # grain runs along the cheek
        gx = x + rnd.random() * w
        cr.set_line_width(0.4 + rnd.random() * 1.1)
        cr.set_source_rgba(*((0.16, 0.08, 0.03) if rnd.random() > 0.35 else (0.85, 0.58, 0.36)), 0.10 + rnd.random() * 0.22)
        cr.move_to(gx, y - 2)
        yy, step = y, h / 4
        while yy < y + h:
            d = (rnd.random() - 0.5) * 5
            cr.curve_to(gx + d, yy + step * 0.3, gx - d, yy + step * 0.7, gx + d * 0.3, yy + step + 2)
            yy += step
        cr.stroke()
