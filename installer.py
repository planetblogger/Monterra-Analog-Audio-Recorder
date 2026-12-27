#!/usr/bin/python3
# Monterra Analog Audio Recorder – graphical installer; the work is done by install.sh
# License: GPL-3.0-or-later
import os
import re
import subprocess
import sys

os.environ["GDK_BACKEND"] = "wayland"         # before Gdk is loaded
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from monterra_analog import VERSION  # noqa: E402
from monterra_analog.texts import LANG  # noqa: E402
from monterra_analog.window import Gdk, Gio, GLib, Gtk, Picture, css, label  # noqa: E402

del os.environ["GDK_BACKEND"]                 # the program started from here sets it itself

APP = os.path.expanduser("~/.local/share/monterra-analog-audio-recorder")
T = {
    "en": {"title": "Set up Monterra Analog Audio Recorder", "lang": "Language",
           "text": "Plays records, cassettes and tapes from a USB audio grabber through your sound card, with VU meters, "
                   "recording to WAV or MP3 and covers from the internet.",
           "install": "Install", "update": "Update", "remove": "Remove", "close": "Close", "start": "Open Monterra Analog Audio Recorder",
           "new": "Version %s – no password needed", "old": "Version %s is installed – this is version %s",
           "done": "Monterra Analog Audio Recorder is ready. You will find it in the menu under Sound & Video.",
           "removed": "Monterra Analog Audio Recorder has been removed. Your recordings stay.", "fail": "That did not work"},
    "de": {"title": "Monterra Analog Audio Recorder einrichten", "lang": "Sprache",
           "text": "Spielt Schallplatten, Kassetten und Tonbänder von einem USB-Audio-Grabber über deine Soundkarte, mit "
                   "VU-Metern, Aufnahme als WAV oder MP3 und Covern aus dem Internet.",
           "install": "Installieren", "update": "Aktualisieren", "remove": "Entfernen", "close": "Schließen",
           "start": "Monterra Analog Audio Recorder öffnen", "new": "Version %s – ohne Passwort",
           "old": "Installiert ist Version %s – dies ist Version %s",
           "done": "Monterra Analog Audio Recorder ist bereit. Du findest es im Menü unter Unterhaltungsmedien.",
           "removed": "Monterra Analog Audio Recorder wurde entfernt. Deine Aufnahmen bleiben erhalten.", "fail": "Das hat nicht geklappt"},
    "es": {"title": "Configurar Monterra Analog Audio Recorder", "lang": "Idioma",
           "text": "Reproduce vinilos, casetes y cintas desde una capturadora de audio USB por tu tarjeta de sonido, con "
                   "vúmetros, grabación en WAV o MP3 y portadas de Internet.",
           "install": "Instalar", "update": "Actualizar", "remove": "Eliminar", "close": "Cerrar",
           "start": "Abrir Monterra Analog Audio Recorder", "new": "Versión %s, sin contraseña",
           "old": "Está instalada la versión %s; esta es la versión %s",
           "done": "Monterra Analog Audio Recorder está listo. Lo encontrarás en el menú, en Sonido y vídeo.",
           "removed": "Monterra Analog Audio Recorder se ha eliminado. Tus grabaciones se conservan.", "fail": "No ha funcionado"},
}


def installed():
    try:
        with open(os.path.join(APP, "monterra_analog", "__init__.py"), encoding="utf-8") as f:
            return re.search(r'VERSION = "([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError):
        return None


class Installer(Gtk.Window):
    def __init__(self):
        super().__init__(resizable=False)
        css(self, "ma-window")
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_from_file(os.path.join(HERE, "icons", "monterra-analog-audio-recorder.svg"))
        self.hb = Gtk.HeaderBar(show_close_button=True)
        self.set_titlebar(self.hb)
        self.lang = LANG
        self.connect("destroy", Gtk.main_quit)
        self.build()

    def build(self):
        t = T[self.lang]
        if self.get_child():
            self.get_child().destroy()
        self.hb.set_title(t["title"])
        b = css(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24), "ma-root")
        self.add(b)
        c = self.get_style_context().get_color(Gtk.StateFlags.NORMAL)
        dark = c.red + c.green + c.blue > 1.5
        b.pack_start(Picture(os.path.join(HERE, "assets", "hero-%s.jpg" % ("dark" if dark else "light")), 648, 180, 16), False, False, 0)
        b.pack_start(label("Monterra Analog Audio Recorder", "ma-title", margin_top=6), False, False, 0)
        self.text = label(t["text"], "ma-desc", width=72)
        b.pack_start(self.text, False, False, 0)
        old = installed()
        self.info = label(t["old"] % (old, VERSION) if old else t["new"] % VERSION, "ma-small")
        b.pack_start(self.info, False, False, 0)
        self.box = h = Gtk.Box(spacing=10, margin_top=8)
        c = Gtk.ComboBoxText(tooltip_text=t["lang"])
        for k, n in (("de", "Deutsch"), ("en", "English"), ("es", "Español")):
            c.append(k, n)
        c.set_active_id(self.lang)
        c.connect("changed", lambda w: (setattr(self, "lang", w.get_active_id()), GLib.idle_add(self.build)))
        h.pack_start(c, False, False, 0)
        go = css(Gtk.Button(label=t["update"] if old else t["install"]), "suggested-action")
        go.connect("clicked", lambda *_a: self.run("--text"))
        h.pack_end(go, False, False, 0)
        rm = Gtk.Button(label=t["remove"], sensitive=bool(old))
        rm.connect("clicked", lambda *_a: self.run("--remove"))
        h.pack_end(rm, False, False, 0)
        b.pack_start(h, False, False, 0)
        self.show_all()
        go.grab_focus()
        return False

    def run(self, arg):
        self.box.set_sensitive(False)
        p = Gio.Subprocess.new(["bash", os.path.join(HERE, "install.sh"), "--lang=" + self.lang, arg],
                               Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)

        def done(q, res):
            t = T[self.lang]
            _ok, out, _err = q.communicate_utf8_finish(res)
            good, rm = q.get_exit_status() == 0, arg == "--remove"
            self.info.hide()
            self.text.set_text(t["removed" if rm else "done"] if good else t["fail"] + ":\n" + (out or ""))
            for w in self.box.get_children():
                w.destroy()
            self.box.set_sensitive(True)
            c = Gtk.Button(label=t["close"])
            c.connect("clicked", lambda *_a: self.destroy())
            self.box.pack_end(c, False, False, 0)
            if good and not rm:
                s = css(Gtk.Button(label=t["start"]), "suggested-action")
                s.connect("clicked", lambda *_a: (subprocess.Popen([os.path.expanduser("~/.local/bin/monterra-analog-audio-recorder")],
                                                                   start_new_session=True), self.destroy()))
                self.box.pack_end(s, False, False, 0)
            self.box.show_all()
        p.communicate_utf8_async(None, None, done)


if __name__ == "__main__":
    GLib.set_prgname("monterra-analog-audio-recorder-installer")
    prov = Gtk.CssProvider()
    prov.load_from_path(os.path.join(HERE, "monterra_analog", "style.css"))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    Installer()
    Gtk.main()
