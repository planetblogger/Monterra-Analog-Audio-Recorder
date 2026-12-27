# Monterra Analog Audio Recorder – the three devices: record player, cassette deck, tape machine
# License: GPL-3.0-or-later
# Each deck draws its still parts once (base) and only the moving ones again and again (moving).
import math

import cairo

from .draw import (Layer, art, circle, color, conic, fitted, hgrad, lamp, lgrad, mix, rgb, rgrad, rings, rrect, screw, shadow, shine, text, vgrad)
from .panel import housing

W, H = 760, 344
GREEN = "#34d058"
TAU = math.tau


def sign(cr, x, y, r):
    """The Monterra picture, sun over waves, as a round label"""
    cr.save()
    cr.translate(x - r, y - r)
    cr.scale(r / 256, r / 256)
    circle(cr, 256, 256, 256)
    cr.clip()
    cr.set_source(vgrad(0, 512, (0, "#5AC8FA"), (0.55, "#1E88F0"), (1, "#3A4FD8")))
    cr.paint()
    cr.set_source_rgba(1, 1, 1, 0.95)
    circle(cr, 345, 175, 44)
    cr.fill()
    for a, p in ((0.42, (0, 322, 70, 262, 140, 246, 210, 284, 270, 318, 330, 296, 400, 258, 450, 232, 490, 236, 512, 248)),
                 (0.85, (0, 398, 90, 344, 170, 338, 260, 372, 340, 402, 420, 378, 512, 344, 512, 344, 512, 344, 512, 344))):
        cr.move_to(p[0], p[1])
        for i in range(2, 20, 6):
            cr.curve_to(*p[i:i + 6])
        cr.line_to(512, 512)
        cr.line_to(0, 512)
        cr.close_path()
        cr.set_source_rgba(1, 1, 1, a)
        cr.fill()
    cr.restore()


class Deck:
    COUNTER = (0, 0)                           # middle of the counter
    SWITCHES = {}                              # choice: x, y, w, h
    PLAY = STOP = None                         # keys: x, y, w, h – STOP None = one key for both

    def __init__(self, metal, scale, cover=None, names=("", ""), single=False, speed="33", tape="C60", reel="540"):
        """cover: picture of the album, names: artist and album; single: a 17 cm record lies on the platter, else 30 cm;
        tape: length of the cassette; reel: metres of tape on the reel"""
        self.metal, self.scale, self.cover, self.names = metal, scale, cover, names
        self.single, self.speed, self.tape, self.reel = single, speed, tape, reel
        self.angle = 0.0
        self.digits = Layer(13, 20 * 11, scale, self._digits)
        self.layers()

    # -------------------------------------------------- shared parts
    def brand(self, cr, x, y, sub):
        text(cr, "MONTERRA", x, y, 15, self.metal.ink, 0.92, 700, 0.26)
        text(cr, sub, x, y + 16, 7.6, self.metal.ink, 0.62, 600, 0.2)

    def _digits(self, cr):
        cr.set_source_rgb(0.07, 0.07, 0.08)
        cr.paint()
        for i in range(11):
            text(cr, str(i % 10), 6.5, 10 + 20 * i, 14, "#f2efe6", 1, 600)

    def counter_box(self):
        x, y = self.COUNTER
        return (x - 38, y - 12, 76, 24)

    def reset_box(self):
        x, y, w, h = self.counter_box()
        return (x + w + 10, y + 2, 22, h - 4)

    def switches(self, cr, st):
        """Rows of keys of which one is always chosen"""
        m = self.metal
        for k, (x, y, w, h) in self.SWITCHES.items():
            sel = k in st.chosen
            m.button(cr, x, y, w, h, 5, sel)
            name = k[3:] if k.startswith("NR ") else k.lstrip("C")
            if w > 44:                         # with a lamp
                lamp(cr, x + 10, y + h / 2, 2.4, GREEN, sel and st.on)
                text(cr, name, x + w / 2 + 5, y + h / 2, 10.5, m.ink, 0.95, 700)
            else:
                text(cr, name, x + w / 2, y + h / 2, 9.5, GREEN if sel and st.on else m.ink, 0.95, 700)

    def reset(self, cr, st):
        x, y, w, h = self.reset_box()
        self.metal.button(cr, x, y, w, h, 5, st.held == "counter")
        text(cr, "0", x + w / 2, y + h / 2 + (0.8 if st.held == "counter" else 0), 10.5, self.metal.ink, 0.95, 700)

    def counter_base(self, cr, name="COUNTER"):
        x, y, w, h = self.counter_box()
        self.metal.well(cr, x, y, w, h, 4)
        cr.set_source_rgb(0.03, 0.03, 0.035)
        rrect(cr, x, y, w, h, 4)
        cr.fill()
        text(cr, name, x + w / 2, y + h + 10, 7.2, self.metal.ink, 0.65, 700, 0.2)
        text(cr, "RESET", x + w + 21, y + h + 10, 6, self.metal.ink, 0.65, 700, 0.1)

    def counter(self, cr, secs):
        """Minutes and seconds on number wheels; the wheels roll at the end of a second"""
        x, y, w, h = self.counter_box()
        cr.save()
        cr.rectangle(x + 2, y + 2, w - 4, h - 4)
        cr.clip()
        cr.set_source_rgb(0.03, 0.03, 0.035)
        cr.paint()
        s = secs % 6000
        part = max(0.0, (s % 1) - 0.75) * 4    # the last quarter of a second
        n = int(s)
        wheels = ((n // 600, 10, n % 600 == 599), (n // 60 % 10, 10, n % 60 == 59), (n // 10 % 6, 6, n % 10 == 9), (n % 10, 10, True))
        for i, (d, base, rolls) in enumerate(wheels):
            wx = x + 6 + i * 15 + (6 if i > 1 else 0)
            off = part if rolls else 0.0
            for k, value in ((0, d), (1, (d + 1) % base)):
                if k and not off:
                    continue
                cr.save()
                cr.rectangle(wx, y + 2, 13, h - 4)
                cr.clip()
                cr.rectangle(wx, y + 2 + (k - off) * 20, 13, 20)
                cr.clip()
                cr.translate(wx, y + 2 + (k - off - value) * 20)
                self.digits.put(cr)
                cr.restore()
            cr.set_source(vgrad(y + 2, y + h - 2, (0, "#000", 0.75), (0.32, "#000", 0), (0.5, "#fff", 0.10), (0.7, "#000", 0), (1, "#000", 0.75)))
            cr.rectangle(wx, y + 2, 13, h - 4)
            cr.fill()
        cr.set_source_rgb(0.95, 0.94, 0.9)
        for dy in (-3.4, 3.4):
            circle(cr, x + w / 2, y + h / 2 + dy, 1.2)
            cr.fill()
        cr.restore()

    def keys(self, cr, on, held):
        """The keys, pressed or not"""
        m = self.metal
        for name, box, play in (("play", self.PLAY, True), ("stop", self.STOP, False)):
            if not box:
                continue
            x, y, w, h = box
            down = held == name or (name == "play" and on)
            m.button(cr, x, y, w, h, 6, down)
            m.symbol(cr, x + w / 2, y + h / 2 + (1 if down else 0), 12, play, GREEN if down and play else None)

    def key_area(self):
        b = [q for q in (self.PLAY, self.STOP) if q]
        x0, y0 = min(q[0] for q in b), min(q[1] for q in b)
        return (x0 - 5, y0 - 5, max(q[0] + q[2] for q in b) - x0 + 10, max(q[1] + q[3] for q in b) - y0 + 13)

    # -------------------------------------------------- per deck, besides layers(), base(cr) for what stands still, moving(cr, st) and advance(seconds, st)

    def turning(self):
        """Rectangles that change with every picture while it runs"""
        return []

    def slow(self):
        """The same for what changes now and then: arm, amount of tape"""
        return []


# ==================================================================== record player
class Turntable(Deck):
    CX, CY, R = 252, 172, 143                  # platter, as large as a 12-inch record
    LABEL = 47
    SMALL, SMALL_LABEL = 83.5, 42              # a single in the same scale
    GAPS, SMALL_GAPS = (66, 84, 99, 112, 127), ()
    PX, PY = 500, 92                           # arm axis
    ARM = 262
    COUNTER = (622, 103)
    PLAY = (577, 249, 118, 44)
    SWITCHES = {"33": (583, 141, 48, 25), "45": (641, 141, 48, 25), "30": (583, 192, 48, 25), "17": (641, 192, 48, 25)}
    TURNS, SMALL_TURNS = 733, 225              # grooves on one side: 22 minutes at 33 rpm, 5 minutes at 45

    @classmethod
    def side(cls, single, speed):
        """Seconds of music on one side – at 45 rpm the arm moves faster"""
        return (cls.SMALL_TURNS if single else cls.TURNS) * 60 / (45 if speed == "45" else 100 / 3)

    def layers(self):
        self.disc = self.R
        if self.single:
            self.disc, self.LABEL, self.GAPS = self.SMALL, self.SMALL_LABEL, self.SMALL_GAPS
        self.first = self.disc - 4.5           # radius of the first and of the last groove
        self.last = self.LABEL + (8 if self.single else 14)
        d = 2 * self.LABEL + 4
        self.label = Layer(d, d, self.scale, self._label, -d / 2, -d / 2)

    def reach(self, r):
        """Arm angle that puts the stylus on radius r"""
        dx, dy = self.CX - self.PX, self.CY - self.PY
        d = math.hypot(dx, dy)
        return math.atan2(dy, dx) - math.acos((d * d + self.ARM ** 2 - r * r) / (2 * d * self.ARM))

    REST = math.radians(121.5)

    def arm_angle(self, st):
        """st.arm: 0 on its rest, 1 on the record; st.groove: 0 at the edge, 1 at the label"""
        groove = self.reach(self.first - st.groove * (self.first - self.last))
        return self.REST + (groove - self.REST) * st.arm

    def base(self, cr):
        m = self.metal
        housing(cr, m, W, H, 21)
        x, y, r = self.CX, self.CY, self.R
        # platter
        shadow(cr, lambda c: circle(c, x, y, r + 8), 12, 0.5, dy=5)
        cr.set_source_rgba(0, 0, 0, 0.5)
        circle(cr, x, y, r + 14)
        cr.fill()
        conic(cr, x, y, r + 12.5, shine(rgb("#ffffff"), rgb("#7e8188"), 1, 2, 0.10), math.radians(-55))
        for ring, n in ((r + 9.4, 180), (r + 5.6, 150)):         # strobe dots
            for i in range(n):
                a = TAU * i / n
                cr.set_source_rgba(0.08, 0.08, 0.1, 0.72)
                circle(cr, x + ring * math.cos(a), y + ring * math.sin(a), 1.15)
                cr.fill()
        if self.single:                        # rubber mat around the small record
            cr.set_source(rgrad(x, y, 0, r, (0, "#1d1d20"), (0.95, "#2a2a2e"), (1, "#161618")))
            circle(cr, x, y, r + 1)
            cr.fill()
            for q in range(92, 142, 6):
                cr.set_line_width(2.2)
                cr.set_source_rgba(0, 0, 0, 0.5)
                circle(cr, x, y, q)
                cr.stroke()
                cr.set_line_width(0.7)
                cr.set_source(vgrad(y - q, y + q, (0, "#fff", 0.05), (1, "#fff", 0.16)))
                circle(cr, x, y, q + 1.4)
                cr.stroke()
            r = self.disc
            shadow(cr, lambda c: circle(c, x, y, r - 2), 6, 0.55, dy=3)
        # record
        cr.set_source_rgba(0, 0, 0, 0.55)
        circle(cr, x, y + 1.2, r + 1.8)
        cr.fill()
        cr.set_source(rgrad(x, y, 0, r, (0, "#17171a"), (0.93, "#101012"), (1, "#26262a")))
        circle(cr, x, y, r)
        cr.fill()
        cr.save()
        circle(cr, x, y, r - 0.6)
        cr.clip()
        rings(cr, x, y, self.last - 2, r - 5, 0.85, 0.16, 8)
        for q in self.GAPS:                    # gaps between the songs
            cr.set_source_rgba(0, 0, 0, 0.75)
            cr.set_line_width(1.6)
            cr.arc(x, y, q, 0, TAU)
            cr.stroke()
            cr.set_source_rgba(1, 1, 1, 0.09)
            cr.set_line_width(0.6)
            cr.arc(x, y, q + 1.1, 0, TAU)
            cr.stroke()
        cr.restore()
        white, clear = (1, 1, 1), 0.0
        s = []
        for a0, a1, al in ((0.055, 0.075, 0.42), (0.13, 0.05, 0.16), (0.555, 0.075, 0.36), (0.63, 0.05, 0.14)):
            s += [(a0 - a1 * 0.62, (*white, clear)), (a0 - a1 * 0.2, (*white, al * 0.45)), (a0, (*white, al)),
                  (a0 + a1 * 0.2, (*white, al * 0.45)), (a0 + a1 * 0.45, (*white, clear))]
        s = sorted(((a % 1, c) for a, c in s), key=lambda q: q[0])
        cr.push_group()
        conic(cr, x, y, r - 1.5, s, math.radians(-100))
        g = cr.pop_group()
        cr.set_source(g)
        cr.mask(rgrad(x, y, self.LABEL, r, (0, "#000", 0.35), (0.12, "#000", 0.9), (0.9, "#000", 1), (1, "#000", 0.5)))
        cr.set_line_width(0.8)
        cr.set_source(vgrad(y - r, y + r, (0, "#fff", 0.35), (0.5, "#fff", 0.05), (1, "#fff", 0.16)))
        circle(cr, x, y, r - 0.6)
        cr.stroke()
        # arm base
        px, py = self.PX, self.PY
        shadow(cr, lambda c: circle(c, px, py, 32), 7, 0.4, dy=4)
        conic(cr, px, py, 33, shine(m.knob_hi, m.knob_lo, 1, 2, 0.1), math.radians(-40))
        cr.set_line_width(1)
        cr.set_source_rgba(1, 1, 1, 0.5)
        circle(cr, px, py, 32.5)
        cr.stroke()
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, px, py, 26)
        cr.stroke()
        for i in range(24):
            a = math.radians(-150 + i * 9)
            cr.set_source_rgba(0, 0, 0, 0.5)
            cr.set_line_width(0.9)
            cr.move_to(px + 27 * math.cos(a), py + 27 * math.sin(a))
            cr.line_to(px + (31 if i % 4 == 0 else 29.5) * math.cos(a), py + (31 if i % 4 == 0 else 29.5) * math.sin(a))
            cr.stroke()
        # arm rest
        a = self.REST
        rx, ry = px + 150 * math.cos(a), py + 150 * math.sin(a)
        shadow(cr, lambda c: circle(c, rx + 2, ry + 2, 7), 3, 0.35)
        cr.set_source(rgrad(rx - 2, ry - 3, 0, 11, (0, "#6a6c72"), (1, "#141518")))
        circle(cr, rx, ry, 8.5)
        cr.fill()
        # right side
        self.brand(cr, 636, 42, "STEREO TURNTABLE")
        self.counter_base(cr, "TIME")
        text(cr, "START · STOP", 636, 306, 7.4, m.ink, 0.65, 700, 0.2)
        text(cr, "RPM", 636, 177, 7.2, m.ink, 0.65, 700, 0.2)
        text(cr, "SIZE CM", 636, 228, 7.2, m.ink, 0.65, 700, 0.2)

    def _label(self, cr):
        r = self.LABEL
        cr.set_source_rgb(0.05, 0.05, 0.06)
        circle(cr, 0, 0, r + 1)
        cr.fill()
        if self.cover:
            art(cr, self.cover, -r, -r, 2 * r, True)
            cr.set_line_width(0.7)
            cr.set_source_rgba(1, 1, 1, 0.35)
            circle(cr, 0, 0, r - 0.6)
            cr.stroke()
        else:
            self._print(cr, r)
        if self.single:                        # large hole with the adapter in it
            cr.set_source_rgb(0.03, 0.03, 0.04)
            circle(cr, 0, 0, 18.6)
            cr.fill()
            cr.set_source(rgrad(0, 0, 2, 17.5, (0, "#e9ebef"), (0.7, "#c3c6cc"), (1, "#8b8e96")))
            circle(cr, 0, 0, 17.4)
            cr.fill()
            for i in range(3):
                a = TAU * i / 3
                cr.set_source_rgb(0.2, 0.21, 0.24)
                circle(cr, 11 * math.cos(a), 11 * math.sin(a), 2.6)
                cr.fill()

    def _print(self, cr, r):
        """The printed label"""
        sign(cr, 0, 0, r)
        cr.set_source(vgrad(-r, r, (0, "#0a2a66", 0.0), (0.55, "#0a2a66", 0.0), (1, "#0a2a66", 0.25)))
        circle(cr, 0, 0, r)
        cr.fill()
        text(cr, "MONTERRA", 0, -29, 6.6, "#ffffff", 0.98, 700, 0.18)
        side = 29.5 if self.single else 27     # beside the hole
        text(cr, "A", -side, -3, 11, "#ffffff", 0.98, 700)
        text(cr, "45" if self.speed == "45" else "33⅓", side, -1, 7.5 if self.speed == "45" else 6.4 if not self.single else 5.4, "#ffffff", 0.98, 700)
        text(cr, "STEREO", 0, 31, 5.4, "#2a4fb8", 0.95, 700, 0.2)
        cr.set_line_width(0.7)
        cr.set_source_rgba(1, 1, 1, 0.55)
        circle(cr, 0, 0, r - 2.5)
        cr.stroke()

    def turning(self):
        d = self.LABEL + 2
        return [(self.CX - d, self.CY - d, 2 * d, 2 * d)]

    def slow(self):
        return [(225, 24, 335, 318)]

    def moving(self, cr, st):
        cr.save()
        cr.translate(self.CX, self.CY)
        cr.rotate(self.angle)
        self.label.put(cr)
        cr.restore()
        x, y = self.CX, self.CY                # spindle, its light stands still
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, x + 1.4, y + 2, 4.6)
        cr.fill()
        cr.set_source(rgrad(x - 1.2, y - 1.4, 0, 4.4, (0, "#ffffff"), (0.5, "#b9bcc3"), (1, "#5c5f66")))
        circle(cr, x, y, 3.8)
        cr.fill()
        self._arm(cr, st)
        m = self.metal
        self.switches(cr, st)
        x, y, w, h = self.PLAY
        m.button(cr, x, y, w, h, 9, st.held == "play")
        lamp(cr, x + 20, y + h / 2, 3.4, GREEN, st.on)
        m.symbol(cr, x + w / 2 + 6, y + h / 2, 15, not st.on)

    def _arm(self, cr, st):
        a, n = self.arm_angle(st), self.ARM
        up = 1 - st.down

        def tube(c, half):
            c.rectangle(-22, -half, n - 24, 2 * half)

        def head(c, grow=0.0):                 # headshell, turned inwards
            c.save()
            c.translate(n - 28, 0)
            c.rotate(math.radians(21))
            rrect(c, -4 - grow, -7.5 - grow, 34 + 2 * grow, 15 + 2 * grow, 3 + grow)
            c.restore()

        def weight(c, grow=0.0):
            rrect(c, -50 - grow, -12 - grow, 25 + 2 * grow, 24 + 2 * grow, 4 + grow)
        cr.save()
        cr.translate(self.PX + 3 + 3 * up, self.PY + 5 + 6 * up)      # shadow, further away while lifted
        cr.rotate(a)
        for g, al in ((3.2 + 2 * up, 0.07), (2.0 + up, 0.10), (0.8, 0.14)):
            cr.set_source_rgba(0, 0, 0, al)
            tube(cr, 3.2 + g)
            cr.fill()
            head(cr, g)
            cr.fill()
            weight(cr, g)
            cr.fill()
        cr.restore()
        cr.save()
        cr.translate(self.PX, self.PY)
        cr.rotate(a)
        flip = math.cos(a) < 0                 # light always comes from above
        hi = [(0, "#5d6068"), (0.3, "#c9ccd3"), (0.55, "#ffffff"), (0.75, "#d5d8de"), (1, "#7d8088")]
        if not flip:
            hi = [(1 - p, c) for p, c in reversed(hi)]
        cr.set_source(vgrad(-12, 12, (0, "#17181b"), (0.45, "#3a3c42"), (0.72, "#7b7e86"), (0.85, "#4a4c52"), (1, "#1b1c1f")))
        weight(cr)
        cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.rectangle(-31, -12, 1, 24)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.85)
        cr.rectangle(-30, -12, 0.8, 24)
        cr.fill()
        cr.set_source(vgrad(-3.3, 3.3, *hi))
        tube(cr, 3.3)
        cr.fill()
        cr.set_source(vgrad(-4.6, 4.6, *hi))
        cr.rectangle(n - 40, -4.6, 9, 9.2)
        cr.fill()
        cr.save()
        cr.translate(n - 28, 0)
        cr.rotate(math.radians(21))
        cr.set_source(vgrad(-7.5, 7.5, (0, "#0f1012"), (0.6, "#33353b"), (0.85, "#5a5d65"), (1, "#232428")))
        rrect(cr, -4, -7.5, 34, 15, 3)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.3)
        cr.set_line_width(0.7)
        rrect(cr, -3.6, -7.1, 33.2, 14.2, 2.7)
        cr.stroke()
        for q in (6, 20):
            circle(cr, q, -3.6, 1.3)
            circle(cr, q, 3.6, 1.3)
        cr.set_source_rgba(0.85, 0.86, 0.9, 0.9)
        cr.fill()
        cr.set_source_rgb(0.12, 0.53, 0.94)    # cartridge
        cr.rectangle(24, -4.4, 6, 8.8)
        cr.fill()
        cr.set_line_width(2)                   # finger lift
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgb(0.75, 0.77, 0.8)
        cr.move_to(12, -7.5)
        cr.curve_to(13, -13, 17, -15, 21, -16)
        cr.stroke()
        cr.restore()
        cr.restore()
        x, y = self.PX, self.PY                # bearing above the tube
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, x + 1.5, y + 2.5, 14.5)
        cr.fill()
        cr.set_source(rgrad(x - 4, y - 6, 0, 22, (0, "#ffffff"), (0.45, "#b4b7be"), (1, "#54575e")))
        circle(cr, x, y, 13.5)
        cr.fill()
        cr.set_source(rgrad(x - 1, y - 2, 0, 7, (0, "#6a6d74"), (1, "#202125")))
        circle(cr, x, y, 5.2)
        cr.fill()

    def advance(self, dt, st):
        self.angle = (self.angle + dt * st.motor * (200 if self.speed == "33" else 270) * math.pi / 180) % TAU


# ==================================================================== cassette deck
class Cassette(Deck):
    BAY = (54, 30, 416, 284)
    CX, CY, CW, CH = 262, 166, 356, 226
    HUBS = ((188, 160), (336, 160))
    SLOT = (150, 128, 224, 64)
    BARE = 36                                  # radius of the empty hub
    # seconds on one side; radius of the full hub. Longer tapes are thinner, so C60, C90 and C120 fill the hub alike
    KINDS = {"C46": (23 * 60, 65.5), "C60": (30 * 60, 72), "C90": (45 * 60, 72), "C120": (60 * 60, 72)}
    SWITCHES = {**{k: (523 + i * 44.7, 117, 38, 23) for i, k in enumerate(KINDS)},
                **{"NR " + k: (523 + i * 60, 160, 52, 23) for i, k in enumerate(("OFF", "B", "C"))}}
    COUNTER = (595, 82)
    PLAY = (523, 246, 82, 54)
    STOP = (613, 246, 82, 54)

    def layers(self):
        self.FULL = self.KINDS[self.tape][1]
        self.hub = Layer(50, 50, self.scale, self._hub, -25, -25)
        x, y, w, h = self.SLOT
        self.glass = Layer(w, h, self.scale, self._glass, x, y)

    def base(self, cr):
        m = self.metal
        housing(cr, m, W, H, 31)
        x, y, w, h = self.BAY
        m.well(cr, x, y, w, h, 14)
        cr.set_source(vgrad(y, y + h, (0, "#060607"), (0.2, "#141518"), (1, "#26272b")))
        rrect(cr, x, y, w, h, 14)
        cr.fill()
        cr.save()
        rrect(cr, x, y, w, h, 14)
        cr.clip()
        self._cassette(cr)
        cr.set_source(vgrad(y + h - 34, y + h, (0, "#1f2024"), (0.08, "#3a3b41"), (1, "#141518")))      # lower edge of the door
        cr.rectangle(x, y + h - 30, w, 30)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.rectangle(x, y + h - 30, w, 0.8)
        cr.fill()
        text(cr, "STEREO CASSETTE", x + w / 2, y + h - 14.5, 8, "#d9dbe0", 0.8, 700, 0.34)
        cr.restore()
        self.brand(cr, 609, 34, "CASSETTE DECK")
        text(cr, "TAPE LENGTH", 609, 149, 7.2, m.ink, 0.65, 700, 0.2)
        text(cr, "NOISE REDUCTION", 609, 192, 7.2, m.ink, 0.65, 700, 0.2)
        self.counter_base(cr)
        text(cr, "PLAY", self.PLAY[0] + 41, 315, 7.4, m.ink, 0.65, 700, 0.2)
        text(cr, "STOP", self.STOP[0] + 41, 315, 7.4, m.ink, 0.65, 700, 0.2)
        cr.set_line_width(1)
        for yy, c, a in ((203, "#000", 0.22), (204, "#fff", 0.2 if m.dark else 0.8), (232, "#000", 0.22), (233, "#fff", 0.2 if m.dark else 0.8)):
            color(cr, c, a)
            cr.move_to(523, yy + 0.5)
            cr.line_to(695, yy + 0.5)
            cr.stroke()
        text(cr, "MOTOR", 558, 218, 7.6, m.ink, 0.75, 700, 0.18, 0)
        text(cr, "SIGNAL", 634, 218, 7.6, m.ink, 0.75, 700, 0.18, 0)

    def _cassette(self, cr):
        x, y, w, h = self.CX - self.CW / 2, self.CY - self.CH / 2, self.CW, self.CH

        def body(c):
            rrect(c, x, y, w, h, 11)
        shadow(cr, body, 12, 0.7, dy=5)
        cr.set_source(lgrad(x, y, x + w * 0.4, y + h, (0, "#4b4e56"), (0.5, "#33353b"), (1, "#212226")))
        body(cr)
        cr.fill()
        cr.set_line_width(1.2)
        cr.set_source(vgrad(y, y + h, (0, "#fff", 0.5), (0.3, "#fff", 0.10), (1, "#fff", 0.06)))
        rrect(cr, x + 0.8, y + 0.8, w - 1.6, h - 1.6, 10)
        cr.stroke()
        # paper label
        lx, ly, lw, lh = x + 15, y + 14, w - 30, 152
        cr.set_source_rgba(0, 0, 0, 0.45)
        rrect(cr, lx - 1, ly - 0.5, lw + 2, lh + 2.5, 8)
        cr.fill()
        cr.save()
        rrect(cr, lx, ly, lw, lh, 7)
        cr.clip()
        cr.set_source(vgrad(ly, ly + lh, (0, "#fbf8f0"), (1, "#ece6d8")))
        cr.paint()
        for i, c in enumerate(("#5AC8FA", "#1E88F0", "#3A4FD8", "#8A5BE0", "#FF6F61", "#FFB14A")):
            color(cr, c)
            cr.rectangle(lx, ly + 58 + i * 11.5, lw, 11.6)
            cr.fill()
        cr.set_source(hgrad(lx, lx + lw, (0, "#fff", 0.16), (0.5, "#fff", 0), (1, "#000", 0.08)))
        cr.rectangle(lx, ly + 58, lw, 69)
        cr.fill()
        cr.set_line_width(0.8)
        for q in (27, 42):
            cr.set_source_rgba(0.2, 0.25, 0.4, 0.35)
            cr.move_to(lx + 56, ly + q)
            cr.line_to(lx + lw - 16, ly + q)
            cr.stroke()
        cr.restore()
        if self.cover:
            art(cr, self.cover, lx + 4, ly + 6, 46)
        else:
            rrect(cr, lx + 13, ly + 13, 27, 29, 4)
            color(cr, "#1E88F0")
            cr.fill()
            text(cr, "A", lx + 26.5, ly + 28, 18, "#ffffff", 1, 800)
        if any(self.names):
            fitted(cr, self.names[0], lx + 56, ly + 19.5, 11, 205, "#27304a", 0.95, 700, 0, 0)
            fitted(cr, self.names[1], lx + 56, ly + 35, 10, 245, "#27304a", 0.8, 600, 0, 0)
        else:
            text(cr, "MONTERRA", lx + 56, ly + 20, 9, "#27304a", 0.95, 700, 0.22, 0)
            text(cr, "ANALOG", lx + 56, ly + 35, 8, "#27304a", 0.6, 600, 0.22, 0)
        text(cr, self.tape, lx + lw - 17, ly + 17, 13, "#27304a", 0.95, 800, 0, 1)
        text(cr, "STEREO", lx + 14, ly + 140, 7, "#27304a", 0.75, 700, 0.2, 0)
        text(cr, "2 × %d MIN" % (self.KINDS[self.tape][0] // 60), lx + lw - 14, ly + 140, 7, "#27304a", 0.75, 700, 0.12, 1)
        # the opening for the hubs
        sx, sy, sw, sh = self.SLOT
        cr.set_source(vgrad(sy - 5, sy + sh + 5, (0, "#5a5d65"), (1, "#26272b")))
        rrect(cr, sx - 5, sy - 5, sw + 10, sh + 10, 37)
        cr.fill()
        # lower part with the holes for the tape machine
        by = y + h - 46

        def foot(c):
            c.move_to(x + 58, y + h - 1)
            c.line_to(x + 68, by)
            c.line_to(x + w - 68, by)
            c.line_to(x + w - 58, y + h - 1)
            c.close_path()
        shadow(cr, foot, 3, 0.4, dy=0)
        cr.set_source(vgrad(by, y + h, (0, "#50535b"), (0.12, "#3b3d44"), (1, "#26272b")))
        foot(cr)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.22)
        cr.set_line_width(0.8)
        cr.move_to(x + 68, by + 0.5)
        cr.line_to(x + w - 68, by + 0.5)
        cr.stroke()
        for dx, r in ((-78, 6), (78, 6), (-42, 4.5), (42, 4.5)):
            cr.set_source_rgb(0.03, 0.03, 0.035)
            circle(cr, self.CX + dx, y + h - (16 if r == 6 else 13), r)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.18)
            cr.set_line_width(0.7)
            cr.arc(self.CX + dx, y + h - (16 if r == 6 else 13), r, 0.3, 2.8)
            cr.stroke()
        for n, (sx, sy) in enumerate(((x + 10, y + 9), (x + w - 10, y + 9), (x + 10, y + h - 10), (x + w - 10, y + h - 10), (self.CX, y + h - 26))):
            screw(cr, sx, sy, 3.6, 0.3 + n, True)

    def _hub(self, cr):
        cr.set_source(rgrad(0, -4, 2, 25, (0, "#ffffff"), (0.75, "#eceae4"), (1, "#b9b6ae")))
        circle(cr, 0, 0, 23)
        cr.fill()
        cr.set_line_width(0.8)
        cr.set_source_rgba(0, 0, 0, 0.35)
        circle(cr, 0, 0, 22.6)
        cr.stroke()
        cr.set_source_rgb(0.045, 0.045, 0.05)
        circle(cr, 0, 0, 14.5)
        cr.fill()
        cr.set_source_rgb(0.93, 0.92, 0.89)
        for i in range(6):
            cr.save()
            cr.rotate(TAU * i / 6)
            rrect(cr, 8.5, -2.1, 7.5, 4.2, 1.2)
            cr.fill()
            cr.restore()
        cr.set_source_rgb(0.62, 0.61, 0.58)    # mark, so that the turning is seen
        circle(cr, 18.8, 0, 1.7)
        cr.fill()

    def _glass(self, cr):
        x, y, w, h = self.SLOT
        rrect(cr, x, y, w, h, 32)
        cr.clip()
        cr.set_source(vgrad(y, y + h, (0, "#000", 0.5), (0.2, "#000", 0.05), (0.75, "#000", 0), (1, "#fff", 0.10)))
        cr.paint()
        cr.set_source(lgrad(x, y, x + 60, y + h * 1.6, (0, "#fff", 0.0), (0.45, "#fff", 0.0), (0.5, "#fff", 0.13), (0.8, "#fff", 0.06), (0.84, "#fff", 0)))
        cr.paint()
        cr.set_source_rgba(1, 1, 1, 0.5)
        cr.set_line_width(0.8)
        for i in range(5):                     # scale of the tape window
            q = x + w / 2 - 24 + i * 12
            cr.move_to(q, y + h - 4)
            cr.line_to(q, y + h - (12 if i % 2 == 0 else 9))
        cr.stroke()

    def packs(self, st):
        """Radius of the tape left and right – the amount of tape stays the same"""
        a, b = self.FULL ** 2, self.BARE ** 2
        return math.sqrt(a + (b - a) * st.groove), math.sqrt(b + (a - b) * st.groove)

    def turning(self):
        return [self.SLOT]

    def moving(self, cr, st):
        x, y, w, h = self.SLOT
        cr.save()
        rrect(cr, x, y, w, h, 32)
        cr.clip()
        cr.set_source(vgrad(y, y + h, (0, "#0c0c0e"), (1, "#1d1e21")))
        cr.paint()
        for (hx, hy), r in zip(self.HUBS, self.packs(st)):
            cr.set_source(rgrad(hx, hy, 20, r, (0, "#3c2a20"), (0.6, "#57402f"), (0.94, "#4a3527"), (1, "#7a5a42")))
            circle(cr, hx, hy, r)
            cr.fill()
        for (hx, hy), a in zip(self.HUBS, (self.angle, self.angle2)):
            cr.save()
            cr.translate(hx, hy)
            cr.rotate(-a)
            self.hub.put(cr)
            cr.restore()
        self.glass.put(cr, True)
        cr.restore()
        self.keys(cr, st.on, st.held)
        self.switches(cr, st)
        lamp(cr, 546, 218, 3.4, GREEN, st.on)
        lamp(cr, 622, 218, 3.4, "#ff9f0a", st.signal)

    angle2 = 0.0

    def advance(self, dt, st):
        r1, r2 = self.packs(st)
        k = 150 * dt * st.motor
        self.angle = (self.angle + k / r1) % TAU
        self.angle2 = (self.angle2 + k / r2) % TAU


# ==================================================================== tape machine
class Reels(Deck):
    AT = ((172, 152), (588, 152))
    LARGE = 126                                # reel of 18 cm; the others in the same scale
    # seconds on one side at 19 cm/s; radius of the reel: 13, 15, 18 cm, and 18 cm with thinner long-play tape
    KINDS = {"270": (1420, 91), "360": (1895, 105), "540": (2840, 126), "730": (3840, 126)}
    SWITCHES = {k: (292.5 + i * 45, 212, 40, 24) for i, k in enumerate(KINDS)}
    COUNTER = (380, 94)
    PLAY = (344, 125, 34, 29)
    STOP = (382, 125, 34, 29)
    ROLLS = ((292, 300), (468, 300))

    def layers(self):
        self.R = self.KINDS[self.reel][1]
        self.size = self.R / self.LARGE
        self.FULL, self.BARE = 110 * self.size, 52 * self.size
        d = 2 * self.R + 4
        self.flange = Layer(d, d, self.scale, self._flange, -d / 2, -d / 2)
        self.light = Layer(d, d, self.scale, self._light, -d / 2, -d / 2)
        self.pack = [None, None]

    def base(self, cr):
        m = self.metal
        housing(cr, m, W, H, 41)
        for x, y in self.AT:
            shadow(cr, lambda c, x=x, y=y: circle(c, x, y, self.R - 4), 13, 0.5, dy=8)
            cr.set_source(rgrad(x, y, 0, self.R - 6, (0, mix(m.low, (0, 0, 0), 0.5)), (1, mix(m.low, (0, 0, 0), 0.3))))
            circle(cr, x, y, self.R - 5)
            cr.fill()
        self.brand(cr, 380, 40, "STEREO TAPE")
        self.counter_base(cr)
        text(cr, "METRES · 19 CM/S", 380, 246, 7.2, m.ink, 0.65, 700, 0.14)
        if self.cover:
            shadow(cr, lambda c: rrect(c, 358, 163, 44, 44, 3), 4, 0.4)
            art(cr, self.cover, 358, 162, 44)
        # heads
        for x, y in self.ROLLS:
            shadow(cr, lambda c, x=x, y=y: circle(c, x, y, 11), 4, 0.4)
            conic(cr, x, y, 12, shine(rgb("#ffffff"), rgb("#75787f"), 1, 2, 0.1), math.radians(-50))
            cr.set_source_rgba(0.1, 0.1, 0.12, 0.9)
            circle(cr, x, y, 3.2)
            cr.fill()

    def _tape(self, cr, st):
        r1, r2 = self.packs(st)
        cr.set_line_width(2.2)
        for (rx, ry), (px, py), r, s in ((self.AT[0], self.ROLLS[0], r1, -1), (self.AT[1], self.ROLLS[1], r2, 1)):
            q = 12.5                           # outer tangent from the roller to the tape on the reel
            dx, dy = px - rx, py - ry
            d = math.hypot(dx, dy)
            a = math.atan2(dy, dx) + s * -math.acos((r - q) / d)
            cr.move_to(rx + r * math.cos(a), ry + r * math.sin(a))
            cr.line_to(px + q * math.cos(a), py + q * math.sin(a))
            color(cr, "#6a4b37")
            cr.stroke()
        cr.move_to(self.ROLLS[0][0], self.ROLLS[0][1] + 12.8)
        cr.line_to(self.ROLLS[1][0], self.ROLLS[1][1] + 12.8)
        cr.stroke()

    def _heads(self, cr):
        x, y, w, h = 314, 268, 132, 60
        shadow(cr, lambda c: rrect(c, x + 2, y + 2, w - 4, h - 4, 9), 6, 0.45)
        cr.set_source(vgrad(y, y + h, (0, "#4a4c53"), (0.08, "#2f3136"), (1, "#17181b")))
        rrect(cr, x, y, w, h, 9)
        cr.fill()
        cr.set_line_width(0.9)
        cr.set_source(vgrad(y, y + h, (0, "#fff", 0.5), (0.3, "#fff", 0.08), (1, "#fff", 0.05)))
        rrect(cr, x + 0.6, y + 0.6, w - 1.2, h - 1.2, 8.5)
        cr.stroke()
        sign(cr, x + w / 2, y + 23, 12)
        text(cr, "ANALOG", x + w / 2, y + 47, 7.6, "#e4e6ea", 0.85, 700, 0.3)

    def _flange(self, cr):
        cr.scale(self.size, self.size)
        r = self.LARGE
        cr.set_source(rgrad(0, 0, 20, r, (0, "#d7d9de"), (0.8, "#c9ccd2"), (0.965, "#dfe1e5"), (1, "#8e9199")))
        circle(cr, 0, 0, r)
        cr.fill()

        def opening(c, a):
            half = math.radians(40)
            r0, r1 = 47, 107
            c.new_path()
            c.arc(0, 0, r1, a - half, a + half)
            c.arc_negative(0, 0, r0, a + half * 0.72, a - half * 0.72)
            c.close_path()
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for i in range(3):
            a = TAU * i / 3 - TAU / 4
            cr.set_source_rgba(0.25, 0.26, 0.29, 0.75)
            cr.set_line_width(12.5)
            opening(cr, a)
            cr.stroke()
            cr.set_operator(cairo.OPERATOR_CLEAR)
            cr.set_line_width(10)
            opening(cr, a)
            cr.stroke_preserve()
            cr.fill()
            cr.set_operator(cairo.OPERATOR_OVER)
        for i in range(3):
            a = TAU * i / 3 + TAU / 4          # on the three arms
            cr.set_source_rgba(0.2, 0.21, 0.24, 0.8)
            circle(cr, 66 * math.cos(a), 66 * math.sin(a), 2.4)
            cr.fill()
            cr.save()
            cr.rotate(a + TAU / 4)
            text(cr, "MONTERRA", 0, -98, 5.6, "#3a3d45", 0.8, 700, 0.1)
            cr.restore()
        # centre
        cr.set_source(rgrad(0, 0, 0, 27, (0, "#f4f5f7"), (1, "#a9acb4")))
        circle(cr, 0, 0, 26)
        cr.fill()
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.set_line_width(0.9)
        circle(cr, 0, 0, 26)
        cr.stroke()
        cr.set_source_rgb(0.12, 0.12, 0.14)
        circle(cr, 0, 0, 10)
        cr.fill()
        for i in range(3):
            cr.save()
            cr.rotate(TAU * i / 3)
            rrect(cr, 6, -2.4, 13, 4.8, 2)
            cr.fill()
            cr.restore()
        cr.set_source(rgrad(-1.5, -2, 0, 7, (0, "#ffffff"), (1, "#777a82")))
        circle(cr, 0, 0, 5.6)
        cr.fill()

    def _light(self, cr):
        s = [(p, (*c[:3], c[3])) for p, c in (
            (0.00, (1, 1, 1, 0.55)), (0.06, (1, 1, 1, 0.18)), (0.16, (0, 0, 0, 0.10)), (0.25, (0, 0, 0, 0.22)), (0.38, (0, 0, 0, 0.08)),
            (0.45, (1, 1, 1, 0.14)), (0.50, (1, 1, 1, 0.45)), (0.56, (1, 1, 1, 0.14)), (0.68, (0, 0, 0, 0.10)), (0.77, (0, 0, 0, 0.22)),
            (0.90, (0, 0, 0, 0.05)), (0.95, (1, 1, 1, 0.18)))]
        conic(cr, 0, 0, self.R, s, math.radians(-58))
        cr.set_line_width(1)
        cr.set_source(vgrad(-self.R, self.R, (0, "#fff", 0.9), (0.5, "#fff", 0.1), (1, "#000", 0.35)))
        circle(cr, 0, 0, self.R - 0.5)
        cr.stroke()

    def packs(self, st):
        a, b = self.FULL ** 2, self.BARE ** 2
        return math.sqrt(a + (b - a) * st.groove), math.sqrt(b + (a - b) * st.groove)

    def _pack(self, i, r):
        """The wound tape; made anew when it has become visibly thicker or thinner"""
        p = self.pack[i]
        if not p or abs(p[0] - r) > 0.25:
            def paint(cr):
                conic(cr, 0, 0, r, shine(rgb("#7d5b44"), rgb("#33231a"), 1, 2, 0.12), math.radians(-58))
                rings(cr, 0, 0, 30 * self.size, r, 1.3, 0.10, 6)
                cr.set_source_rgba(0, 0, 0, 0.45)
                cr.set_line_width(1.2)
                circle(cr, 0, 0, r)
                cr.stroke()
                cr.set_source(rgrad(0, 0, 0, 48 * self.size, (0, "#e9eaee"), (1, "#b5b8bf")))
                circle(cr, 0, 0, 47 * self.size)
                cr.fill()
            d = 2 * self.R
            p = self.pack[i] = (r, Layer(d, d, self.scale, paint, -d / 2, -d / 2))
        return p[1]

    def turning(self):
        r = self.R + 1
        return [(x - r, y - r, 2 * r, 2 * r) for x, y in self.AT]

    def slow(self):
        return [(46, 160, 668, 170)]

    def moving(self, cr, st):
        self._tape(cr, st)
        self._heads(cr)
        for i, ((x, y), r, a) in enumerate(zip(self.AT, self.packs(st), (self.angle, self.angle2))):
            cr.save()
            cr.translate(x, y)
            self._pack(i, r).put(cr)
            cr.save()
            cr.rotate(-a)
            self.flange.put(cr)
            cr.restore()
            self.light.put(cr)
            cr.restore()
        self.switches(cr, st)
        self.keys(cr, st.on, st.held)

    angle2 = 1.0

    def advance(self, dt, st):
        r1, r2 = self.packs(st)
        k = 175 * dt * st.motor
        self.angle = (self.angle + k / r1) % TAU
        self.angle2 = (self.angle2 + k / r2) % TAU


DECKS = {"record": Turntable, "cassette": Cassette, "tape": Reels}
