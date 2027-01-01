# Monterra Analog Audio Recorder – the window, in the layout of the Monterra family
# License: GPL-3.0-or-later
import os
import signal

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import VERSION, cover, recorder  # noqa: E402
from .app import NAME  # noqa: E402
from .chooser import Chooser  # noqa: E402
from .decks import DECKS, sign  # noqa: E402
from .draw import art, rrect  # noqa: E402
from .settings import FILE  # noqa: E402
from .texts import _  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
APP_ID = "io.github.planetblogger.MonterraAnalogAudioRecorder"
COVER = os.path.join(os.path.dirname(FILE), "cover")               # the picture that is in use, for the next start
PACKAGES = "gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good"


def css(widget, *classes):
    for c in classes:
        widget.get_style_context().add_class(c)
    return widget


def label(text, *classes, wrap=True, width=70, **kw):
    lab = Gtk.Label(label=text, xalign=0.0, **kw)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lab.set_max_width_chars(width)
    return css(lab, *classes)


def is_dark(widget):
    c = widget.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    return 0.299 * c.red + 0.587 * c.green + 0.114 * c.blue > 0.5


class Picture(Gtk.DrawingArea):
    """Picture in target size, sharp on every scale; radius for the hero picture"""

    def __init__(self, path, w, h, radius=0):
        super().__init__(valign=Gtk.Align.CENTER)
        self.path, self.w, self.h, self.radius, self.pix = path, w, h, radius, None
        self.set_size_request(w, h)
        self.connect("draw", self._draw)
        self.connect("notify::scale-factor", lambda *_a: self.load())
        self.load()

    def load(self):
        k = self.get_scale_factor()
        try:
            _fmt, pw, ph = GdkPixbuf.Pixbuf.get_file_info(self.path)
            f = max(self.w / pw, self.h / ph)
            self.pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(self.path, round(pw * f * k), round(ph * f * k), True)
        except (GLib.Error, TypeError, ZeroDivisionError):
            self.pix = None
        self.queue_draw()

    def _draw(self, _w, cr):
        if not self.pix:
            return
        if self.radius:
            rrect(cr, 0, 0, self.w, self.h, self.radius)
            cr.clip()
        k = self.get_scale_factor()
        cr.scale(1 / k, 1 / k)
        Gdk.cairo_set_source_pixbuf(cr, self.pix, (self.w * k - self.pix.get_width()) / 2, (self.h * k - self.pix.get_height()) / 2)
        cr.paint()


def card_icon(name, size):
    return Picture(os.path.join(ROOT, "assets", "card-%s.svg" % name), size, size)


def sym(name):
    img = Gtk.Image.new_from_icon_name("monterra-analog-audio-recorder-%s-symbolic" % name, Gtk.IconSize.MENU)
    img.set_pixel_size(16)
    return img


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, play):
        super().__init__(application=app, title=NAME)
        from .engine import Engine
        from .settings import Settings
        from .stage import Stage
        css(self, "ma-window")
        self.s = Settings()
        self.set_default_size(*self.s["size"])
        self.set_icon_name("monterra-analog-audio-recorder")
        self.awake, self.calls = 0, 0          # what the desktop is asked not to do now, and the number of that request
        self.quiet = False                     # own changes of the controls do not count as the user's
        self.stage = None
        self.cover = self.surface = None       # the picture for the recordings: its bytes, the same to draw
        self.shown = "off"                     # state of the search, see covered
        self.saved, self.trouble = "", ""      # last recording
        self.cutting, self.result = 0, ""      # recordings being cut; what came out of it
        self.typing = self.shown_time = 0
        self.picked = None                     # artist, album and number of the album chosen from the list
        self.guess = ""                        # artist that was not typed but found with the album
        self.engine = Engine(self.s, self.changed, self.ports, self.level, self.recorded)
        self.stage = Stage(self.s, self.engine, self.toggle, self.sync, self.record)
        self.sheets = []                       # track lists of the album
        self.finder = cover.CoverSearch(self.covered, listed=self.listed)
        self._header()
        body = css(Gtk.Box(), "ma-root")
        self.add(body)
        self._sidebar(body)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body.pack_start(right, True, True, 0)
        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140)
        right.pack_start(self.pages, True, True, 0)
        self.stage.set_property("margin", 14)
        self.pages.add_named(self.stage, "stage")
        self.pages.add_named(self._settings(), "settings")
        self._bar(right)
        self.connect("style-updated", lambda *_a: self.variant())
        self.connect("key-press-event", self.key)
        self.connect("size-allocate", self._sized)
        self.connect("destroy", self._gone)
        self.show_all()
        self.side.set_visible(self.s["side"])
        self.variant()
        self.covered("off", None)
        self._last_cover()
        self.nav.select_row(self.rows[self.s["deck"]])
        self.nav.connect("row-selected", self._chosen)
        self.ports()
        if play or self.s["autoplay"]:
            self.engine.play()
        self.changed()
        self.stage.grab_focus()

    # -------------------------------------------------------------- frame
    def _header(self):
        hb = Gtk.HeaderBar(show_close_button=True, title=NAME)
        self.set_titlebar(hb)
        b = Gtk.Button()
        b.add(sym("sidebar"))
        b.set_tooltip_text(_("Show only the device (F9)"))
        b.get_accessible().set_name(_("Show only the device (F9)"))
        b.connect("clicked", lambda *_a: self.fold())
        hb.pack_start(b)
        b = Gtk.MenuButton()
        b.add(sym("menu"))
        b.set_tooltip_text(_("Menu"))
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=6)
        for text, cb in ((_("Show recordings"), self.show_folder), (_("Sound settings of the system"), self.sound_settings), (_("Keyboard shortcuts"), self.shortcuts),
                         (_("About Monterra Analog Audio Recorder"), self.about)):
            m = Gtk.ModelButton(text=text)
            m.connect("clicked", lambda _w, cb=cb: cb())
            box.pack_start(m, False, False, 0)
        box.show_all()
        pop.add(box)
        b.set_popover(pop)
        hb.pack_end(b)

    def _sidebar(self, body):
        s = self.side = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, no_show_all=False), "ma-sidebar")
        s.set_size_request(264, -1)
        brand = Gtk.Box(spacing=10, margin_bottom=18, margin_start=6)
        brand.pack_start(Picture(os.path.join(ROOT, "icons", "monterra-analog-audio-recorder.svg"), 36, 36), False, False, 0)
        name = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        name.pack_start(label("Monterra Analog", "ma-brand", wrap=False), False, False, 0)
        name.pack_start(label("Audio Recorder", "ma-sub", wrap=False), False, False, 0)
        brand.pack_start(name, False, False, 0)
        s.pack_start(brand, False, False, 0)
        self.nav = css(Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE), "ma-nav")
        self.rows = {}
        for key, name in (("record", _("Record")), ("cassette", _("Cassette")), ("tape", _("Tape")), ("settings", _("Settings"))):
            row = Gtk.ListBoxRow()
            row.key = key
            h = css(Gtk.Box(spacing=10), "ma-step")
            h.pack_start(card_icon(key, 22), False, False, 0)
            h.pack_start(label(name, "ma-navname", wrap=False), True, True, 0)
            row.add(h)
            self.nav.add(row)
            self.rows[key] = row
        s.pack_start(self.nav, False, False, 0)
        s.pack_end(label("Version " + VERSION, "ma-foot", wrap=False, margin_top=14), False, False, 0)
        s.pack_start(self._album(), False, False, 12)
        self.combos = {}
        for key, name, icon in (("output", _("Output"), "speaker"), ("input", _("Input"), "plug")):
            v = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7), "ma-card")
            h = Gtk.Box(spacing=9)
            h.pack_start(card_icon(icon, 22), False, False, 0)
            h.pack_start(label(name, "ma-name", wrap=False), True, True, 0)
            v.pack_start(h, False, False, 0)
            c = Gtk.ComboBoxText()
            c.get_accessible().set_name(name)
            for cell in c.get_cells():         # long device names must not widen the window
                cell.set_property("ellipsize", Pango.EllipsizeMode.END)
                cell.set_property("max-width-chars", 24)
                cell.set_property("width-chars", 10)
            c.connect("changed", self._picked, key)
            self.combos[key] = c
            v.pack_start(c, False, False, 0)
            s.pack_end(v, False, False, 3)
        body.pack_start(s, False, False, 0)

    def _album(self):
        """Artist and album; the cover is looked for while the music plays on"""
        v = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7), "ma-card")
        h = Gtk.Box(spacing=10)
        self.thumb = Gtk.DrawingArea(valign=Gtk.Align.CENTER)
        self.thumb.set_size_request(66, 66)
        self.thumb.connect("draw", self._thumb)
        self.thumb.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.thumb.connect("button-press-event", lambda _w, b: b.button == 1 and b.type == Gdk.EventType.BUTTON_PRESS and self.choose())
        self.away = css(Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU), "ma-away")
        self.away.set_property("no-show-all", True)
        self.away.set_halign(Gtk.Align.END)
        self.away.set_valign(Gtk.Align.START)
        self.away.set_tooltip_text(_("Remove cover"))
        self.away.get_accessible().set_name(_("Remove cover"))
        self.away.connect("clicked", lambda *_a: self._remove_cover())
        over = Gtk.Overlay(valign=Gtk.Align.CENTER)
        over.add(self.thumb)
        over.add_overlay(self.away)
        h.pack_start(over, False, False, 0)
        e = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.artist, self.album, self.piece = Gtk.Entry(), Gtk.Entry(), Gtk.Entry()
        for w, name in ((self.artist, _("Artist")), (self.album, _("Album")), (self.piece, _("Title"))):
            w.set_placeholder_text(name)
            w.get_accessible().set_name(name)
            w.set_width_chars(8)
            w.set_max_length(200)
            if w is self.piece:                # not needed for the search
                w.connect("activate", lambda *_a: self.stage.grab_focus())
                continue
            w.connect("changed", lambda *_a: self.quiet or self.typed(1200))
            w.connect("activate", lambda *_a: self.choose())
            e.pack_start(w, False, False, 0)
        h.pack_start(e, True, True, 0)
        v.pack_start(h, False, False, 0)
        self.piece.set_tooltip_text(_("Written into the recording together with artist, album and cover"))
        v.pack_start(self.piece, False, False, 0)
        h = Gtk.Box(spacing=6)
        self.found = label("", "ma-small", wrap=False)
        self.found.set_ellipsize(Pango.EllipsizeMode.END)
        h.pack_start(self.found, True, True, 0)
        self.other = css(Gtk.Button(label=_("Choose …"), relief=Gtk.ReliefStyle.NONE, no_show_all=True), "ma-link")
        self.other.connect("clicked", lambda *_a: self._other())
        h.pack_start(self.other, False, False, 0)
        v.pack_start(h, False, False, 0)
        self.found.set_text(_("Cover from the internet"))
        return v

    def _thumb(self, _w, cr):
        if self.stage.cover:
            art(cr, self.stage.cover, 0, 0, 66)
            return
        rrect(cr, 0, 0, 66, 66, 6)
        c = self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_source_rgba(c.red, c.green, c.blue, 0.08)
        cr.fill()
        sign(cr, 33, 33, 20)

    def _bar(self, right):
        bar = css(Gtk.Box(spacing=14), "ma-bar")
        self.sum = label("", "ma-name", wrap=False)
        self.hint = label("", "ma-small", wrap=False, selectable=False)
        for w in (self.sum, self.hint):
            w.set_ellipsize(Pango.EllipsizeMode.END)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, valign=Gtk.Align.CENTER)
        v.pack_start(self.sum, False, False, 0)
        v.pack_start(self.hint, False, False, 0)
        bar.pack_start(v, True, True, 0)
        self.go = css(Gtk.Button(label=_("Play"), valign=Gtk.Align.CENTER), "suggested-action", "ma-go")
        self.go.connect("clicked", lambda *_a: self.toggle())
        bar.pack_end(self.go, False, False, 0)
        self.rec = css(Gtk.Button(label=_("Start recording"), valign=Gtk.Align.CENTER), "ma-go")
        self.rec.set_tooltip_text(_("Record to a file (R)"))
        self.rec.connect("clicked", lambda *_a: self.record())
        bar.pack_end(self.rec, False, False, 0)
        right.pack_end(bar, False, False, 0)

    def variant(self):
        if not self.stage:
            return
        dark = is_dark(self)
        ctx = self.side.get_style_context()
        ctx.remove_class("light" if dark else "dark")
        ctx.add_class("dark" if dark else "light")
        self.stage.look(dark)

    def _sized(self, *_a):
        if not (self.is_maximized() or (self.get_window() and self.get_window().get_state() &
                                        (Gdk.WindowState.FULLSCREEN | Gdk.WindowState.TILED | Gdk.WindowState.MAXIMIZED))):
            self.s["size"] = list(self.get_size())

    def _chosen(self, _box, row):
        if not row:
            return
        if row.key == "settings":
            self.pages.set_visible_child_name("settings")
        else:
            self.stage.choose(row.key)
            self.pages.set_visible_child_name("stage")

    def fold(self):
        """Only the device, without the sidebar"""
        self.s["side"] = on = not self.s["side"]
        self.side.set_visible(on)
        if not on and self.pages.get_visible_child_name() == "settings":
            self.nav.select_row(self.rows[self.s["deck"]])

    def full(self):
        w = self.get_window()
        return bool(w and w.get_state() & Gdk.WindowState.FULLSCREEN)

    # -------------------------------------------------------------- settings page
    def _settings(self):
        sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=30, margin_top=26, halign=Gtk.Align.CENTER)
        b.set_size_request(680, -1)
        sc.add(b)
        b.pack_start(label(_("Settings"), "ma-title", margin_bottom=8), False, False, 0)
        self.scales, self.choices = {}, {}

        def group(rows):
            box = css(Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE), "ma-list")
            for icon, name, text, w in rows:
                row = Gtk.ListBoxRow(activatable=False, can_focus=False)
                h = Gtk.Box(spacing=12)
                h.pack_start(card_icon(icon, 34), False, False, 0)
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
                v.pack_start(label(name, "ma-name", wrap=False), False, False, 0)
                v.pack_start(label(text, "ma-small", width=46), False, False, 0)
                h.pack_start(v, True, True, 0)
                w.set_valign(Gtk.Align.CENTER)
                w.get_accessible().set_name(name)
                h.pack_start(w, False, False, 0)
                row.add(h)
                box.add(row)
            b.pack_start(box, False, False, 4)

        def scale(key, name, step, mark):
            from .settings import LIMITS
            w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, *LIMITS[key], step)
            w.set_size_request(170, -1)
            w.set_draw_value(False)
            w.add_mark(mark, Gtk.PositionType.BOTTOM, None)
            shown = label("", "ma-value", wrap=False)
            shown.set_width_chars(9)
            shown.set_xalign(1.0)
            shown.set_valign(Gtk.Align.CENTER)
            w.connect("value-changed", lambda w, key=key: (shown.set_text(self.value(key, w.get_value())),
                                                           self.quiet or self.stage.set_value(key, w.get_value())))
            w.connect("scroll-event", lambda w, _e: w.stop_emission_by_name("scroll-event"))       # the wheel scrolls the page
            w.get_accessible().set_name(name)
            self.scales[key] = w
            h = Gtk.Box(spacing=6)
            h.pack_start(w, False, False, 0)
            h.pack_start(shown, False, False, 0)
            return h

        def choice(key, options):
            w = Gtk.ComboBoxText()
            for k, name in options:
                w.append(str(k), name)
            w.set_active_id(str(self.s[key]))

            def take(w):
                self.s[key] = next(k for k, _n in options if str(k) == w.get_active_id())
                if key == "buffer" and not self.engine.rec:      # during a recording from the next start on
                    self.engine.restart()
                elif key == "light":
                    self.stage.fresh()
                elif key in ("vu", "nr", "nr_out") and not self.quiet:
                    self.engine.apply()
                    self.changed()
            w.connect("changed", take)
            self.choices[key] = w
            return w
        auto = Gtk.Switch(active=self.s["autoplay"])
        auto.connect("notify::active", lambda w, _p: self.s.__setitem__("autoplay", w.get_active()))
        group((("gain", _("Input level"), _("So that loud passages reach 0 VU. If PEAK lights up, turn it down"), scale("gain", _("Input level"), 0.5, 0)),
               ("volume", _("Volume"), _("Does not change what the meters show"), scale("volume", _("Volume"), 1, 100)),
               ("balance", _("Balance"), _("For recordings that are louder on one side"), scale("balance", _("Balance"), 1, 0))))
        group((("light", _("Light of the meters"), _("Colour of the scale"),
                choice("light", (("warm", _("Warm")), ("cool", _("Cool")), ("night", _("Night"))))),
               ("vu", _("0 VU corresponds to"), _("Level at which the needles reach the red range. −18 dBFS is the usual studio value"),
                choice("vu", ((-20, "−20 dBFS"), (-18, "−18 dBFS"), (-14, "−14 dBFS"), (-12, "−12 dBFS"), (-9, "−9 dBFS"))))))
        group((("play", _("Play at program start"), _("Begins as soon as the grabber is there"), auto),
               ("clock", _("Delay"), _("Short suits a television picture. If the sound drops out, choose Safe"),
                choice("buffer", (("short", _("Short")), ("normal", _("Normal")), ("safe", _("Safe")))))))
        kinds = (("off", _("Off")), ("B", "Dolby B"), ("C", "Dolby C"))
        less = (("noise", _("Noise reduction of the cassette"), _("As noted on the cassette. Works with the cassette deck; recordings then have less hiss too"), choice("nr", kinds)),
                ("gain", _("Level of the noise reduction"), _("Treble sounds dull: turn it down. Sharp or hissing: turn it up. First set the input level to 0 VU"),
                 scale("nr_level", _("Level of the noise reduction"), 0.5, 0)),
                ("speaker", _("Encode the output"), _("Only for recording onto a cassette: the connected deck gets the sound with Dolby. Volume at 100%"),
                 choice("nr_out", kinds)))
        for row in less:
            row[3].set_sensitive(self.engine.noise)
        group(less)
        formats = choice("format", (("wav16", "WAV, 16 bit"), ("wav24", "WAV, 24 bit"), ("mp3-320", "MP3, 320 kbit/s"), ("mp3-192", "MP3, 192 kbit/s")))
        folder = Gtk.FileChooserButton(title=_("Folder for recordings"), action=Gtk.FileChooserAction.SELECT_FOLDER)
        folder.set_width_chars(16)
        place = self.s["folder"] or recorder.music_folder()
        folder.set_current_folder(place if self.s["folder"] else os.path.dirname(place))
        folder.connect("file-set", lambda w: self.s.__setitem__("folder", w.get_filename() or ""))
        def switch(key):
            w = Gtk.Switch(active=self.s[key])
            w.connect("notify::active", lambda w, _p: self.s.__setitem__(key, w.get_active()))
            return w
        cut = switch("trim")
        result = choice("result", (("tracks", _("Single tracks")), ("one", _("All in one file"))))
        original = switch("original")
        for w in (result, original):
            cut.bind_property("active", w, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        search = Gtk.Switch(active=self.s["cover"])
        search.connect("notify::active", lambda w, _p: (self.s.__setitem__("cover", w.get_active()), self.typed(1)))
        group((("record", _("Recording format"), _("WAV keeps everything, MP3 takes much less space. The volume knob has no effect on it"), formats),
               ("folder", _("Folder for recordings"), _("Without a choice: “Monterra Analog Audio Recorder” in your music folder"), folder),
               ("scissors", _("Cut recordings"), _("Every single track loses the noise before and after it and gets a fade of one second"), cut),
               ("tracks", _("Result"), _("Single tracks get number and title from the track list of the album, if it fits"), result),
               ("copy", _("Keep the original"), _("The uncut recording stays beside it, in case a quiet passage was taken for a gap"), original),
               ("image", _("Look for cover and track list"),
                _("Sends artist and album to MusicBrainz and the Cover Art Archive, nothing else"), search)))
        self.sync()
        return sc

    def value(self, key, v):
        if key in ("gain", "nr_level"):
            return "%s%.1f dB" % ("+" if v > 0 else "−" if v < 0 else "", abs(v))
        if key == "balance":
            return _("Centre") if round(v) == 0 else "%s %d" % (_("L") if v < 0 else _("R"), abs(round(v)))
        return _("%d%%") % round(v)

    def sync(self):
        """The sliders follow the knobs"""
        self.quiet = True
        for key, w in self.scales.items():
            w.set_value(self.s[key])
        if "nr" in self.choices:
            self.choices["nr"].set_active_id(self.s["nr"])
        self.quiet = False

    # -------------------------------------------------------------- sound
    def level(self, rms, peak):
        if self.stage:
            self.stage.level(rms, peak)
            if self.engine.rec and int(self.engine.rec_time) != self.shown_time:
                self.changed()                 # the running time, once a second

    def toggle(self):
        if self.engine.wanted:
            self.engine.stop()
        else:
            self.engine.play()
        self.changed()

    # -------------------------------------------------------------- recording
    def record(self):
        e = self.engine
        if e.rec or e.armed:
            e.record_stop()
            return
        self.saved = self.trouble = self.result = ""
        names = [n for n in self.words() if n]
        e.record(" – ".join(names) or {"record": _("Record"), "cassette": _("Cassette"), "tape": _("Tape")}[self.s["deck"]])

    def recorded(self, path, problem, job):
        """A recording has ended, well or not"""
        self.trouble = problem
        if path and problem in ("", "gaps"):
            self.saved = path
            if job:
                self.cutting += 1
            recorder.complete(path, *self.words(), self.cover, self.completed, job, self.sheets)
        self.changed()

    def completed(self, r):
        """The recording is cut and has its titles"""
        self.saved = r["path"]
        name, folder = os.path.basename(r["path"]), os.path.basename(os.path.dirname(r["path"]))
        if not r["cut"]:
            self.result = _("Saved: %s") % name
        else:
            self.cutting -= 1
            if r["problem"]:
                self.result = _("Cutting did not work, the whole recording is kept: %s") % name
            elif r["tracks"]:
                self.result = _("1 track") if r["count"] == 1 else _("%d tracks") % r["count"]
                self.result += " " + (_("from the track list") if r["known"] else _("separated by silence, without titles"))
                if r["doubt"]:
                    self.result += " · " + _("please check the end of: %s") % ", ".join(r["doubt"])
                self.result += " · " + folder
            elif not r["count"]:
                self.result = _("Nothing to cut – saved: %s") % name
            else:
                self.result = (_("1 piece") if r["count"] == 1 else _("%d pieces") % r["count"]) + ", %d:%02d · %s" % (
                    *divmod(round(r["seconds"]), 60), name)
        if not r["artist"] and not r["problem"]:
            self.result += " · " + _("without artist")
        self.changed()

    def words(self):
        """Artist, album and title as typed"""
        return [w.get_text().strip() for w in (self.artist, self.album, self.piece)]

    def listed(self, lists):
        """The track lists have arrived"""
        self.sheets = lists
        name = lists[0].get("artist", "") if lists else ""
        if name and self.artist.get_text().strip() in ("", self.guess):              # else the recording would have no artist
            self._fill(name)
            self.guess = name
            self.stage.album(self.surface, name, self.album.get_text().strip())
        if lists and self.shown != "kept":
            t = lists[0]["tracks"]
            self.found.set_text((_("Cover") + ", " if self.shown == "found" else "") + _("%d titles") % len(t))
            self.found.set_tooltip_text("\n".join("%s%s  %s" % (x[3], x[2], x[0]) for x in t))

    def _fill(self, name, album=None):
        """Set artist and album without starting a search"""
        self.quiet = True
        self.artist.set_text(name)
        if album is not None:
            self.album.set_text(album)
        self.quiet = False

    def show_folder(self):
        path = os.path.dirname(self.saved) or self.s["folder"] or recorder.music_folder()
        while not os.path.isdir(path) and path != "/":
            path = os.path.dirname(path)
        try:
            Gtk.show_uri_on_window(self, Gio.File.new_for_path(path).get_uri(), Gdk.CURRENT_TIME)
        except GLib.Error as e:
            print("folder:", e.message)

    # -------------------------------------------------------------- cover
    def typed(self, wait):
        """Search when nothing was typed for a moment"""
        if self.typing:
            GLib.source_remove(self.typing)
        self.typing = GLib.timeout_add(wait, self._search)

    def _search(self):
        self.typing = 0
        if self.guess:                         # it belongs to the album before; what the user has written over it stays
            if self.artist.get_text() == self.guess:
                self._fill("")
            self.guess = ""
        artist, album = self.artist.get_text().strip(), self.album.get_text().strip()
        if self.picked and self.picked[:2] != (artist, album):
            self.picked = None
        if self.s["cover"] and album and self.picked:
            self.finder.search(*self.picked)
        elif self.s["cover"] and album:
            self.finder.search(artist, album)
        else:
            self.finder.cancel()
            self.sheets = []
            self.covered("off", None)
        return False

    def covered(self, state, data):
        """Answer of the search. A cover stays, also for the recordings to come, until another one is found or it is removed"""
        pix = cover.picture(data) if data else None
        if state == "searching":
            self.sheets = []
        elif pix:
            self._keep_cover(data, pix)
        elif state == "found":
            state = "none"
        if state in ("none", "off") and self.cover:
            state = "kept"
        self.shown = state
        if state != "searching":
            self.stage.album(self.surface, self.artist.get_text().strip(), self.album.get_text().strip())
        self.thumb.queue_draw()
        self.found.set_text({"searching": _("Searching …"), "found": _("Cover found"), "none": _("No cover found"), "kept": _("Previous cover"),
                             "busy": _("Server is busy"), "offline": _("No connection")}.get(state, _("Cover from the internet")))
        self.found.set_tooltip_text(self.finder.reason if state in ("busy", "offline") else
                                    _("It is used for every recording until a new one is found") if state == "kept" else None)
        again = state in ("busy", "offline")
        self.other.set_label(_("Try again") if again else _("Choose …"))
        self.other.set_tooltip_text(None if again else _("Show all albums found and choose the right one"))
        self.other.set_visible(state != "searching" and self.s["cover"])
        self.away.set_visible(bool(self.cover))

    def _keep_cover(self, data, pix, save=True):
        """data None = no cover any more. It is kept in a file for the next start"""
        self.cover = data
        self.surface = Gdk.cairo_surface_create_from_pixbuf(pix, 1, None) if pix else None
        if not save:
            return
        try:
            if data:
                os.makedirs(os.path.dirname(COVER), exist_ok=True)
                with open(COVER + ".new", "wb") as f:
                    f.write(data)
                os.replace(COVER + ".new", COVER)
            elif os.path.exists(COVER):
                os.unlink(COVER)
        except OSError as e:
            print("cover:", e)

    def _last_cover(self):
        """The cover of the last time"""
        try:
            with open(COVER, "rb") as f:
                data = f.read()
        except OSError:
            return
        pix = cover.picture(data)
        if pix:
            self._keep_cover(data, pix, False)
            self.covered("off", None)

    def _remove_cover(self):
        if self.shown == "searching":          # otherwise the next one would come right away
            self.finder.cancel()
        self._keep_cover(None, None)
        self.picked = None
        self.covered("off", None)

    def _other(self):
        if self.shown in ("busy", "offline"):
            self.finder.again()
        else:
            self.choose()

    def choose(self):
        """Window with all albums found; what is chosen there stays until another choice or other text"""
        if self.typing:
            GLib.source_remove(self.typing)
            self.typing = 0
        if self.s["cover"]:
            artist, album, _title = self.words()
            Chooser(self, "" if artist == self.guess else artist, album, self.picked and self.picked[2], self.chosen,
                    self._remove_cover if self.cover else None)

    def chosen(self, album):
        self.guess = ""
        self._fill(album["artist"], album["title"])
        self.picked = (album["artist"], album["title"], album["id"])
        self.finder.search(*self.picked)

    # -------------------------------------------------------------- lists
    def ports(self):
        """Fill the two lists; a chosen device that is unplugged stays in the list"""
        self.quiet = True
        for key, found, auto in (("input", self.engine.inputs, _("Automatic (USB grabber)")),
                                 ("output", self.engine.outputs, _("Standard output"))):
            c, chosen = self.combos[key], self.s[key]
            c.remove_all()
            c.append("", auto)
            for p in sorted(found, key=lambda p: (-p.score(), p.name.lower())):
                c.append(p.id, p.name)
            if chosen and all(p.id != chosen for p in found):
                c.append(chosen, _("%s (not connected)") % (self.s[key + "_name"] or chosen))
            c.set_active_id(chosen)
        self.quiet = False
        self.changed()

    def _picked(self, combo, key):
        new = combo.get_active_id()
        if self.quiet or new is None or new == self.s[key]:
            return
        found = self.engine.inputs if key == "input" else self.engine.outputs
        self.s[key] = new
        self.s[key + "_name"] = next((p.name for p in found if p.id == new), "")
        self.engine.restart()
        self.changed()

    def changed(self):
        """Show the state of the engine"""
        if not self.stage:
            return
        e, port = self.engine, self.engine.source or self.engine.find_input()
        out = e.find_output()
        way = "%s → %s" % (port.name if port else "–", out.name if out else _("Standard output"))
        if self.s["nr_out"] != "off" and e.noise:                # must not be forgotten: it sounds too sharp without a cassette deck
            way += " · " + _("output encoded with Dolby %s") % self.s["nr_out"]
        if e.state == "playing":
            title = _("Playing") if e.signal else _("Ready – no signal yet")
            hint = way if e.signal else _("Start the record or tape. If it stays silent, check cable and input level.")
            if e.source and e.source.mic:
                hint = _("This input is a microphone – loudspeakers nearby can whistle.")
        elif e.state == "waiting":
            title = _("Waiting for the USB grabber")
            hint = _("Plug it in – playback then starts by itself.")
        elif e.state == "failed":
            title = _("No sound")
            hint = e.error
            if e.error == "no answer":
                hint = _("The sound system does not answer. Logging out and in again usually helps.")
            if e.error == "missing":
                title, hint = _("Packages are missing"), "sudo apt install " + PACKAGES
        elif not port:
            title = _("No USB grabber found")
            hint = _("Plug it in or choose another input on the left.")
        else:
            title, hint = _("Starting …") if e.wanted else _("Stopped"), way
        if e.rec:
            n = self.shown_time = int(e.rec_time)
            clock = "%d:%02d:%02d" % (n // 3600, n // 60 % 60, n % 60) if n >= 3600 else "%02d:%02d" % divmod(n, 60)
            title, hint = _("Recording") + " · %s · %s" % (clock, GLib.format_size(e.rec_bytes())), e.rec.name
        elif self.trouble:
            hint = {"gaps": _("The drive was too slow, parts of the recording are missing: %s") % os.path.basename(self.saved),
                    "timeout": _("The drive does not answer – the recording is incomplete.")}.get(
                        self.trouble, _("Recording failed: %s") % self.trouble)
        elif self.cutting:
            hint = _("Cutting the recording …")
        elif self.saved and e.state in ("playing", "stopped"):
            hint = self.result or _("Saved: %s") % os.path.basename(self.saved)
        for c in self.combos.values():         # another device would cut the recording in two
            c.set_sensitive(not e.rec)
        self.rec.set_label(_("Stop recording") if e.rec or e.armed else _("Start recording"))
        ctx = self.rec.get_style_context()
        (ctx.add_class if e.rec else ctx.remove_class)("destructive-action")
        self.sum.set_text(title)
        self.hint.set_text(hint)
        self.hint.set_tooltip_text(hint)
        self.hint.set_selectable(e.error == "missing")
        self.go.set_label(_("Stop") if e.wanted else _("Play"))
        self.stage.update()
        self.stay_awake()

    def stay_awake(self):
        """While music plays the computer does not suspend; while recording there is no screensaver and no lock screen either"""
        flags = Gtk.ApplicationInhibitFlags
        recording = bool(self.engine.rec or self.engine.armed)
        want = flags.SUSPEND | flags.IDLE if recording else flags.SUSPEND if self.stage.st.signal else flags(0)
        app, old = self.get_application(), self.calls
        if want == self.awake or not app:      # no app: the window is closed, only the last recording is still being cut
            return
        self.calls = app.inhibit(self, want, _("Recording") if recording else _("Playing")) if want else 0
        if old:                                # after the new request, so that there is no moment without one
            app.uninhibit(old)
        self.awake = want

    def _gone(self, *_a):
        self.finder.cancel()
        self.engine.quit()
        self.s.save()

    def end(self):
        """Close from outside. An open dialog would hold the window back, so it goes first"""
        for w in Gtk.Window.list_toplevels():
            if w is not self and w.get_modal() and w.get_visible():
                w.close()
        self.close()
        return True

    # -------------------------------------------------------------- menu, keys
    def sound_settings(self):
        for cmd in (["cinnamon-settings", "sound"], ["pavucontrol"]):
            if GLib.find_program_in_path(cmd[0]):
                Gio.Subprocess.new(cmd, Gio.SubprocessFlags.NONE)
                return

    def shortcuts(self):
        d = Gtk.Dialog(title=_("Keyboard shortcuts"), transient_for=self, modal=True, use_header_bar=True, resizable=False)
        g = Gtk.Grid(column_spacing=28, row_spacing=10, margin=24)
        for n, (k, t) in enumerate(((_("Space"), _("Play or stop")), ("R", _("Record to a file")), ("+  /  −", _("Volume")), ("M", _("Mute")),
                                    ("1  2  3", _("Record, cassette, tape")), ("F9", _("Only the device")), ("F11", _("Full screen")),
                                    (_("Ctrl+Q"), _("Quit")))):
            g.attach(label(k, "ma-key", wrap=False, halign=Gtk.Align.START), 0, n, 1, 1)
            g.attach(label(t, wrap=False), 1, n, 1, 1)
        css(d.get_content_area(), "ma-root").add(g)
        d.show_all()
        d.run()
        d.destroy()

    def about(self):
        d = Gtk.AboutDialog(transient_for=self, modal=True, program_name=NAME, version=VERSION,
                            logo_icon_name="monterra-analog-audio-recorder", license_type=Gtk.License.GPL_3_0,
                            website="https://github.com/planetblogger/Monterra-Analog-Audio-Recorder", website_label="GitHub",
                            comments=_("Record, cassette and tape through the sound card – part of the Monterra family") + "\n\n" + _("Dolby is a trademark of Dolby Laboratories. This program is neither made nor approved by them."))
        d.run()
        d.destroy()

    def key(self, _w, ev):
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        focus = self.get_focus()
        k = ev.keyval
        if isinstance(focus, Gtk.Entry) and not ctrl and k not in (Gdk.KEY_F9, Gdk.KEY_F11):
            if k == Gdk.KEY_Escape:
                self.stage.grab_focus()
            return k == Gdk.KEY_Escape         # letters and digits belong to the entry
        if k == Gdk.KEY_space and not isinstance(focus, (Gtk.Button, Gtk.ToggleButton, Gtk.Switch, Gtk.ComboBox)):
            self.toggle()
        elif k in (Gdk.KEY_plus, Gdk.KEY_KP_Add, Gdk.KEY_equal):
            self.stage.nudge("volume", 1)
        elif k in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.stage.nudge("volume", -1)
        elif k in (Gdk.KEY_r, Gdk.KEY_R) and not ctrl:
            self.record()
        elif k in (Gdk.KEY_m, Gdk.KEY_M) and not ctrl:
            self.s["mute"] = not self.s["mute"]
            self.engine.apply()
            self.stage.update()
        elif k in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3, Gdk.KEY_KP_1, Gdk.KEY_KP_2, Gdk.KEY_KP_3):
            n = k - (Gdk.KEY_1 if k <= Gdk.KEY_3 else Gdk.KEY_KP_1)
            self.nav.select_row(self.rows[list(DECKS)[n]])
        elif k == Gdk.KEY_F9:
            self.fold()
        elif k == Gdk.KEY_F11 or (k == Gdk.KEY_Escape and self.full()):
            (self.unfullscreen if self.full() else self.fullscreen)()
        elif ctrl and k in (Gdk.KEY_q, Gdk.KEY_w):
            self.close()
        else:
            return False
        return True


def load_style():
    Gtk.IconTheme.get_default().append_search_path(os.path.join(ROOT, "icons"))
    prov = Gtk.CssProvider()
    prov.load_from_path(os.path.join(ROOT, "monterra_analog", "style.css"))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def run(play):
    GLib.set_prgname("monterra-analog-audio-recorder")
    GLib.set_application_name(NAME)
    app = Gtk.Application(application_id=APP_ID)

    def activate(_a):
        win = app.get_active_window()
        if not win:
            load_style()
            win = Window(app, play)
            for n in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):       # ended from outside: finish the recording first
                GLib.unix_signal_add(GLib.PRIORITY_HIGH, n, win.end)
        win.present()
    app.connect("activate", activate)
    return app.run(None)
