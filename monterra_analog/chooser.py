# Monterra Analog Audio Recorder – window with all albums found, to choose the right one
# License: GPL-3.0-or-later
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .cover import AlbumSearch, picture  # noqa: E402
from .draw import art, rrect  # noqa: E402
from .texts import _  # noqa: E402

SIZE = 60                                      # of the pictures in the list


def _label(text, name):
    w = Gtk.Label(label=text, xalign=0.0, ellipsize=Pango.EllipsizeMode.END)
    w.get_style_context().add_class(name)
    return w


class Row(Gtk.ListBoxRow):
    def __init__(self, album, used):
        super().__init__()
        self.album, self.surface, self.waits = album, None, True
        kinds = {"Album": _("Album"), "Single": _("Single"), "EP": "EP", "Compilation": _("Compilation"), "Live": _("Live"),
                 "Soundtrack": _("Soundtrack"), "Broadcast": _("Broadcast"), "Other": _("Other")}
        h = Gtk.Box(spacing=14)
        self.image = Gtk.DrawingArea(valign=Gtk.Align.CENTER)
        self.image.set_size_request(SIZE, SIZE)
        self.image.connect("draw", self._draw)
        h.pack_start(self.image, False, False, 0)
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        v.pack_start(_label(album["title"], "ma-name"), False, False, 0)
        v.pack_start(_label(album["artist"], "ma-desc"), False, False, 0)
        self.about = " · ".join(p for p in (album["year"], ", ".join(kinds.get(k, k) for k in album["kind"])) if p)
        self.line = _label(self.about, "ma-small")
        v.pack_start(self.line, False, False, 0)
        h.pack_start(v, True, True, 0)
        if used:
            h.pack_end(Gtk.Image.new_from_icon_name("object-select-symbolic", Gtk.IconSize.BUTTON), False, False, 4)
        self.add(h)
        if max(len(album["title"]), len(album["artist"])) > 45:
            self.set_tooltip_text("%s\n%s" % (album["title"], album["artist"]))

    def show_picture(self, data):
        self.waits = False
        pix = picture(data) if data else None
        if pix:
            self.surface = Gdk.cairo_surface_create_from_pixbuf(pix, 1, None)
        else:
            self.line.set_text(" · ".join(p for p in (self.about, _("no cover")) if p))
        self.image.queue_draw()

    def _draw(self, w, cr):
        if self.surface:
            art(cr, self.surface, 0, 0, SIZE)
            return
        rrect(cr, 0, 0, SIZE, SIZE, 6)
        c = w.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        cr.set_source_rgba(c.red, c.green, c.blue, 0.08)
        cr.fill()
        if self.waits:                         # three dots: still loading
            cr.set_source_rgba(c.red, c.green, c.blue, 0.3)
            for i in (-1, 0, 1):
                cr.arc(SIZE / 2 + i * 9, SIZE / 2, 2.2, 0, 6.2832)
                cr.fill()


class Chooser(Gtk.Window):
    def __init__(self, parent, artist, album, used, take, remove):
        """used = number of the album in use; take(album); remove() or None = there is no cover to take away"""
        super().__init__(title=_("Choose an album"), transient_for=parent, modal=True, destroy_with_parent=True,
                         type_hint=Gdk.WindowTypeHint.DIALOG, window_position=Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_default_size(560, min(620, max(420, parent.get_size()[1] - 60)))
        self.get_style_context().add_class("ma-window")
        self.used, self.take, self.typing, self.touched = used, take, 0, False
        self.rows = {}
        self.finder = AlbumSearch(self.told, self.pictured)
        self.set_titlebar(Gtk.HeaderBar(show_close_button=True, title=_("Choose an album")))
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.get_style_context().add_class("ma-root")
        self.add(root)

        head = Gtk.Box(spacing=10, margin=16, margin_bottom=8, homogeneous=True)
        self.artist, self.album = Gtk.Entry(text=artist), Gtk.Entry(text=album)
        for w, name in ((self.artist, _("Artist")), (self.album, _("Album"))):
            w.set_placeholder_text(name)
            w.get_accessible().set_name(name)
            w.set_max_length(200)
            w.connect("changed", lambda *_a: self.typed(900))
            w.connect("activate", lambda *_a: self.typed(1))
            head.pack_start(w, True, True, 0)
        root.pack_start(head, False, False, 0)
        line = Gtk.Box(spacing=8, margin_start=18, margin_end=18, margin_bottom=8)
        self.spin = Gtk.Spinner()
        self.state = _label("", "ma-small")
        self.retry = Gtk.Button(label=_("Try again"), relief=Gtk.ReliefStyle.NONE, no_show_all=True)
        self.retry.get_style_context().add_class("ma-link")
        self.retry.connect("clicked", lambda *_a: self._search())
        line.pack_start(self.spin, False, False, 0)
        line.pack_start(self.state, True, True, 0)
        line.pack_end(self.retry, False, False, 0)
        root.pack_start(line, False, False, 0)

        self.list = Gtk.ListBox(activate_on_single_click=False, selection_mode=Gtk.SelectionMode.BROWSE)
        self.list.get_style_context().add_class("ma-list")
        self.list.get_style_context().add_class("ma-albums")
        self.list.connect("row-activated", lambda _l, row: self._take(row))
        self.list.connect("row-selected", lambda _l, row: self.ok.set_sensitive(bool(row)))
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, margin_start=16, margin_end=16, margin_bottom=12)
        scroll.add(self.list)
        root.pack_start(scroll, True, True, 0)

        bar = Gtk.Box(spacing=10)
        bar.get_style_context().add_class("ma-bar")
        self.ok = Gtk.Button(label=_("Use this album"), sensitive=False)
        self.ok.get_style_context().add_class("suggested-action")
        self.ok.get_style_context().add_class("ma-go")
        self.ok.connect("clicked", lambda *_a: self._take(self.list.get_selected_row()))
        no = Gtk.Button(label=_("Cancel"))
        no.connect("clicked", lambda *_a: self.destroy())
        bar.pack_end(self.ok, False, False, 0)
        bar.pack_end(no, False, False, 0)
        if remove:
            away = Gtk.Button(label=_("Remove cover"))
            away.set_tooltip_text(_("Record without this cover"))
            away.connect("clicked", lambda *_a: (self.destroy(), remove()))
            bar.pack_start(away, False, False, 0)
        root.pack_start(bar, False, False, 0)
        self.connect("key-press-event", self._key)
        self.connect("destroy", self._gone)
        self.show_all()
        if artist or album:
            self._search()
        else:
            self.told("empty", [], "")
            self.artist.grab_focus()

    def _key(self, _w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if e.keyval == Gdk.KEY_Down and self.get_focus() in (self.artist, self.album) and self.list.get_selected_row():
            self.list.get_selected_row().grab_focus()
            return True
        return False

    def _gone(self, *_a):
        self.finder.cancel()
        if self.typing:
            GLib.source_remove(self.typing)
            self.typing = 0

    def typed(self, wait):
        """Search when nothing was typed for a moment"""
        self.touched = True
        if self.typing:
            GLib.source_remove(self.typing)
        self.typing = GLib.timeout_add(wait, self._search)

    def _search(self):
        self.typing = 0
        words = self.artist.get_text().strip(), self.album.get_text().strip()
        if any(words):
            self.finder.search(*words)
        else:
            self.finder.cancel()
            self.told("empty", [], "")
        return False

    def told(self, state, albums, reason):
        """The list has arrived, or the reason why not"""
        for row in self.list.get_children():
            row.destroy()
        self.rows = {a["id"]: Row(a, a["id"] == self.used) for a in albums}
        for row in self.rows.values():
            self.list.add(row)
        self.list.show_all()
        self.list.set_visible(bool(albums))
        (self.spin.start if state == "searching" else self.spin.stop)()
        self.spin.set_visible(state == "searching")
        self.state.set_text({
            "searching": _("Searching …"), "none": _("Nothing found – try another spelling or leave a field empty"),
            "busy": _("Server is busy"), "offline": _("No connection"), "empty": _("Type artist or album")}.get(state)
            or (_("1 album found") if len(albums) == 1 else _("%d albums found") % len(albums)))
        self.state.set_tooltip_text(reason or None)
        self.retry.set_visible(state in ("busy", "offline"))
        self.ok.set_sensitive(False)
        if albums:
            row = self.rows.get(self.used) or self.list.get_row_at_index(0)
            self.list.select_row(row)
            if not self.touched:               # do not take the keys away from somebody who is typing
                row.grab_focus()

    def pictured(self, number, data):
        if number in self.rows:
            self.rows[number].show_picture(data)

    def _take(self, row):
        if row:
            album = row.album
            self.destroy()
            self.take(album)
