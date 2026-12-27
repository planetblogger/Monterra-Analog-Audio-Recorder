# Monterra Analog Audio Recorder – drawing tools: metal, shadows, lettering (cairo, sharp on every scale)
# License: GPL-3.0-or-later
import math
import random

import cairo
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

TAU = 2 * math.pi


def rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c + c for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def color(cr, h, a=1.0):
    cr.set_source_rgba(*(rgb(h) if isinstance(h, str) else h), a)


def rrect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -TAU / 4, 0)
    cr.arc(x + w - r, y + h - r, r, 0, TAU / 4)
    cr.arc(x + r, y + h - r, r, TAU / 4, TAU / 2)
    cr.arc(x + r, y + r, r, TAU / 2, TAU * 3 / 4)
    cr.close_path()


def circle(cr, x, y, r):
    cr.new_sub_path()
    cr.arc(x, y, r, 0, TAU)
    cr.close_path()


def vgrad(y0, y1, *stops):
    """stops: (position, colour[, alpha])"""
    return _stops(cairo.LinearGradient(0, y0, 0, y1), stops)


def hgrad(x0, x1, *stops):
    return _stops(cairo.LinearGradient(x0, 0, x1, 0), stops)


def lgrad(x0, y0, x1, y1, *stops):
    return _stops(cairo.LinearGradient(x0, y0, x1, y1), stops)


def rgrad(x, y, r0, r1, *stops):
    return _stops(cairo.RadialGradient(x, y, r0, x, y, r1), stops)


def _stops(g, stops):
    for s in stops:
        c = rgb(s[1]) if isinstance(s[1], str) else s[1]
        g.add_color_stop_rgba(s[0], *c, s[2] if len(s) > 2 else 1.0)
    return g


def shadow(cr, path, size, alpha=0.35, dy=None):
    """Soft shadow of any path: many thin outlines on top of each other. path(cr) draws the shape."""
    cr.save()
    cr.translate(0, size * 0.45 if dy is None else dy)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    n = max(6, min(18, int(size * 1.2)))
    cr.set_source_rgba(0, 0, 0, 1 - (1 - alpha) ** (1.6 / n))
    for i in range(n):
        path(cr)
        cr.set_line_width(2 * size * ((i + 1) / n) ** 1.3)
        cr.stroke_preserve()
        cr.fill()
    cr.restore()


def conic(cr, x, y, r, stops, turn=0.0):
    """Light on turned metal or vinyl: colours run around the centre. stops: (angle 0–1, (r, g, b, a))"""
    m = cairo.MeshPattern()
    pts = [(a * TAU + turn, c) for a, c in stops]
    pts.append((pts[0][0] + TAU, pts[0][1]))
    big = r * 1.02
    for (a0, c0), (a1, c1) in zip(pts, pts[1:]):
        parts = max(1, math.ceil((a1 - a0) / (TAU / 12)))
        for i in range(parts):
            f0, f1 = i / parts, (i + 1) / parts
            b0, b1 = a0 + (a1 - a0) * f0, a0 + (a1 - a0) * f1
            q0, q1 = [tuple(p + (q - p) * f for p, q in zip(c0, c1)) for f in (f0, f1)]
            k = big / math.cos((b1 - b0) / 2)
            m.begin_patch()
            m.move_to(x, y)
            m.line_to(x + k * math.cos(b0), y + k * math.sin(b0))
            m.line_to(x + k * math.cos(b1), y + k * math.sin(b1))
            m.line_to(x, y)
            for corner, q in ((0, q0), (1, q0), (2, q1), (3, q1)):
                m.set_corner_color_rgba(corner, *q)
            m.end_patch()
    cr.save()
    circle(cr, x, y, r)
    cr.clip()
    cr.set_source(m)
    cr.paint()
    cr.restore()


def shine(light, dark, alpha=1.0, n=2, width=0.09):
    """Stops for conic(): n bright cones on a dark ground"""
    out = []
    for i in range(n):
        p = i / n
        out += [(p, (*light, alpha)), (p + width, (*mix(light, dark, 0.75), alpha)), (p + 0.5 / n, (*dark, alpha)),
                (p + 1 / n - width, (*mix(light, dark, 0.75), alpha))]
    return out


def brushed(cr, x, y, w, h, alpha=0.05, seed=3):
    """Fine horizontal lines of brushed aluminium inside the current clip"""
    rnd = random.Random(seed)
    cr.save()
    cr.set_line_width(0.5)
    yy = y
    while yy < y + h:
        v = rnd.random()
        cr.set_source_rgba(*((1, 1, 1) if v > 0.5 else (0, 0, 0)), alpha * abs(v - 0.5) * 2)
        x0 = x + rnd.random() * w * 0.5 - w * 0.25
        cr.move_to(x0, yy)
        cr.line_to(x0 + w * (0.5 + rnd.random()), yy)
        cr.stroke()
        yy += 0.33
    cr.restore()


def rings(cr, x, y, r0, r1, step, alpha, seed=5):
    """Turned grooves"""
    rnd = random.Random(seed)
    r = r0
    while r < r1:
        v = rnd.random()
        cr.set_source_rgba(*((1, 1, 1) if v > 0.5 else (0, 0, 0)), alpha * (0.3 + abs(v - 0.5) * 1.4))
        cr.set_line_width(step * 0.55)
        cr.arc(x, y, r, 0, TAU)
        cr.stroke()
        r += step


def text(cr, s, x, y, size, h, a=1.0, weight=600, space=0.0, align=0.5, family="Inter, Ubuntu, sans-serif"):
    """Lettering; align 0 left, 0.5 centre, 1 right; y = middle of the capitals"""
    lay = PangoCairo.create_layout(cr)
    f = Pango.FontDescription.from_string(family)
    f.set_weight(Pango.Weight(weight) if weight in (400, 500, 600, 700, 800) else Pango.Weight.NORMAL)
    f.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(f)
    if space:
        at = Pango.AttrList()
        at.insert(Pango.attr_letter_spacing_new(int(space * size * Pango.SCALE)))
        lay.set_attributes(at)
    lay.set_text(s, -1)
    w = lay.get_pixel_extents()[1].width - space * size
    base = lay.get_baseline() / Pango.SCALE
    cr.move_to(x - w * align, y + size * 0.364 - base)
    color(cr, h, a)
    PangoCairo.show_layout(cr, lay)
    return w


def art(cr, surf, x, y, size, round_=False):
    """Cover picture, cut to a square or circle"""
    w, h = surf.get_width(), surf.get_height()
    k = size / min(w, h)
    cr.save()
    if round_:
        circle(cr, x + size / 2, y + size / 2, size / 2)
    else:
        rrect(cr, x, y, size, size, size * 0.05)
    cr.clip()
    cr.translate(x + (size - w * k) / 2, y + (size - h * k) / 2)
    cr.scale(k, k)
    cr.set_source_surface(surf, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_BEST)
    cr.paint()
    cr.restore()


def fitted(cr, s, x, y, size, room, *rest, **kw):
    """Lettering that is shortened to the room it has"""
    cr.save()
    cr.rectangle(-9999, -9999, 1, 1)
    cr.clip()
    full = s
    while text(cr, s, 0, 0, size, *rest, **kw) > room and len(full) > 1:
        full = full[:-1].rstrip()
        s = full + "…"
    cr.restore()
    text(cr, s, x, y, size, *rest, **kw)


def screw(cr, x, y, r=4.2, turn=0.6, dark=False):
    c0, c1 = ("#5a5b60", "#1d1e21") if dark else ("#fdfdfe", "#a3a5ab")
    cr.set_source(rgrad(x, y + r * 0.35, r * 0.7, r * 1.7, (0, "#000", 0.35), (1, "#000", 0)))
    circle(cr, x, y + r * 0.35, r * 1.7)
    cr.fill()
    cr.set_source(lgrad(x - r, y - r, x + r, y + r, (0, c0), (1, c1)))
    circle(cr, x, y, r)
    cr.fill()
    cr.save()
    cr.translate(x, y)
    cr.rotate(turn)
    cr.set_line_width(r * 0.32)
    cr.set_source_rgba(0, 0, 0, 0.55)
    cr.move_to(-r * 0.68, 0)
    cr.line_to(r * 0.68, 0)
    cr.stroke()
    cr.restore()


def lamp(cr, x, y, r, h, on):
    """Small round indicator light, with a glow when on"""
    c = rgb(h)
    if on:
        cr.set_source(rgrad(x, y, 0, r * 4.5, (0, c, 0.55), (0.35, c, 0.18), (1, c, 0)))
        circle(cr, x, y, r * 4.5)
        cr.fill()
    cr.set_source_rgba(0, 0, 0, 0.45)
    circle(cr, x, y, r * 1.35)
    cr.fill()
    body = mix(c, (1, 1, 1), 0.25) if on else mix(c, (0.08, 0.08, 0.09), 0.78)
    cr.set_source(rgrad(x - r * 0.3, y - r * 0.35, 0, r * 1.5, (0, mix(body, (1, 1, 1), 0.65 if on else 0.25)), (0.5, body),
                        (1, mix(body, (0, 0, 0), 0.35))))
    circle(cr, x, y, r)
    cr.fill()


class Metal:
    """Colours of the housings: silver with a light theme, graphite with a dark one"""

    def __init__(self, dark):
        self.dark = dark
        if dark:
            self.top, self.mid, self.low = rgb("#4a4c52"), rgb("#36383d"), rgb("#26272b")
            self.ink = "#e9eaee"
            self.knob_hi, self.knob_lo = rgb("#8d9098"), rgb("#2c2d31")
            self.lines = 0.10
        else:
            self.top, self.mid, self.low = rgb("#f6f7f9"), rgb("#dddfe3"), rgb("#bfc2c8")
            self.ink = "#2b2d33"
            self.knob_hi, self.knob_lo = rgb("#ffffff"), rgb("#9b9ea6")
            self.lines = 0.09

    def well(self, cr, x, y, w, h, r):
        """Edge of a recess in the plate: dark above, light below"""
        cr.set_line_width(1.6)
        cr.set_source(vgrad(y, y + h, (0, "#000", 0.55), (0.5, "#000", 0.2), (1, "#fff", 0.25 if self.dark else 0.95)))
        rrect(cr, x - 0.8, y - 0.8, w + 1.6, h + 1.6, r + 0.8)
        cr.stroke()

    def button(self, cr, x, y, w, h, r=6, down=False):
        if not down:
            shadow(cr, lambda c: rrect(c, x + 1, y + 1, w - 2, h - 2, r), 3, 0.35, dy=1.8)
        cr.set_source_rgba(0, 0, 0, 0.5)
        rrect(cr, x - 1, y - 1, w + 2, h + 2, r + 1)
        cr.fill()
        a, b = (self.top, self.mid) if not down else (mix(self.low, (0, 0, 0), 0.12), self.mid)
        cr.set_source(vgrad(y, y + h, (0, a), (1, b)))
        rrect(cr, x, y, w, h, r)
        cr.fill()
        cr.set_line_width(1)
        cr.set_source(vgrad(y, y + h, (0, "#fff", (0.3 if self.dark else 0.95) * (0.25 if down else 1)), (0.4, "#fff", 0.0), (1, "#000", 0.12)))
        rrect(cr, x + 0.5, y + 0.5, w - 1, h - 1, r - 0.5)
        cr.stroke()

    def symbol(self, cr, x, y, s, play, lit=None):
        """▶ or ■ on a key"""
        color(cr, lit or self.ink, 1 if lit else 0.8)
        if play:
            cr.move_to(x - s * 0.42, y - s * 0.55)
            cr.line_to(x + s * 0.58, y)
            cr.line_to(x - s * 0.42, y + s * 0.55)
            cr.close_path()
        else:
            rrect(cr, x - s * 0.45, y - s * 0.45, s * 0.9, s * 0.9, s * 0.1)
        cr.fill()


class Layer:
    """A picture drawn once in the needed sharpness and then only copied"""

    def __init__(self, w, h, scale, paint, ox=0.0, oy=0.0):
        self.ox, self.oy, self.scale = ox, oy, scale
        self.surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, math.ceil(w * scale)), max(1, math.ceil(h * scale)))
        cr = cairo.Context(self.surf)
        cr.scale(scale, scale)
        cr.translate(-ox, -oy)
        paint(cr)
        self.surf.flush()

    def put(self, cr, exact=False):
        """Copy to where it was drawn; exact = not turned, so it is laid on whole pixels and stays sharp"""
        cr.save()
        cr.translate(self.ox, self.oy)
        if exact:
            k = cr.get_target().get_device_scale()[0]
            x, y = cr.user_to_device(0, 0)
            cr.translate(*cr.device_to_user_distance(round(x * k) / k - x, round(y * k) / k - y))
        cr.scale(1 / self.scale, 1 / self.scale)
        cr.set_source_surface(self.surf, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR)
        cr.paint()
        cr.restore()
