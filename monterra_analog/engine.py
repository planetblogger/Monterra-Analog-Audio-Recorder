# Monterra Analog Audio Recorder – sound: grabber → input level → balance → meter → (recording) → volume → sound card
# License: GPL-3.0-or-later
# All sound work is done by GStreamer (C code); Python only gets the meter values.
import os
import re
import threading

import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from .recorder import FORMATS, WAV_LIMIT, Recorder, file_for, music_folder  # noqa: E402
from . import noise  # noqa: E402
from .texts import _  # noqa: E402

RATE = 48000                                   # the rate PipeWire works with by default
LEVEL_EVERY = 20                               # ms between two meter values
BUFFERS = {"short": (60, 10), "normal": (120, 20), "safe": (240, 20)}     # ms: whole buffer, one step
SIGNAL_DB, SIGNAL_HOLD = -50.0, 10.0           # peak that counts as music, seconds a pause may last
FADE = 0.25                                    # seconds, no click when starting
RETRIES = 3
DOLBY = 3.0                                    # Dolby level (200 nWb/m on the tape) lies 3 dB above 0 VU
DRIFT_EVERY, DRIFT_WAIT = 2, 6                 # seconds between two looks at the clocks, and before the first one
DRIFT_CALM, DRIFT_MOST = 0.3, 0.6              # share of the buffer: begin anew in a calm moment, begin anew at once
START_S = 5                                    # so long the sound system may take to begin
STOPPED, WAITING, PLAYING, FAILED = "stopped", "waiting", "playing", "failed"

GRABBER = re.compile(r"grabber|capture|video|em28|easy.?cap|stk11|ms21|usb2\.0|usb.?audio|audio.?codec|pnp|line|phono|turntable", re.I)
NOT_GRABBER = re.compile(r"web.?cam|camera|headset|microphone|\bmic\b|mikrofon|kamera", re.I)


class Port:
    """One input or output of the sound system"""

    def __init__(self, dev):
        self.name = dev.get_display_name() or ""
        self.id = dev.create_element(None).get_property("device")
        p = dev.get_properties()
        self.output = dev.has_classes("Audio/Sink")
        self.monitor = p.get_string("device.class") == "monitor" or (not self.output and self.id.endswith(".monitor"))
        self.usb = p.get_string("device.bus") == "usb" or ".usb-" in self.id

        self.mic = not self.output and bool(NOT_GRABBER.search(self.name + " " + self.id) or (
            not self.usb and p.get_string("device.form_factor") in ("internal", "microphone", "webcam", "headset")))

    def score(self):
        """How likely is this the grabber? 0 = no"""
        if self.output or self.monitor or not self.usb:
            return 0
        if self.mic:
            return 1
        return 3 if GRABBER.search(self.name + " " + self.id) else 2


def best_input(ports):
    """The input to offer when none was chosen yet – only USB devices, never the built-in microphone"""
    found = sorted((p for p in ports if p.score()), key=lambda p: -p.score())
    return found[0] if found else None


def calm_gstreamer():
    """GStreamer's list of devices stumbles over sound formats it does not know, such as DTS-HD or TrueHD of an HDMI output,
    and complains once for each. The device is listed all the same, so this one complaint is left out; all others are shown"""
    def report(domain, level, text, *_a):
        if not (text and "gst_caps_append" in text and "caps2" in text):
            GLib.log_default_handler(domain, level, text, None)
    GLib.log_set_handler("GStreamer", GLib.LogLevelFlags.LEVEL_CRITICAL, report, None)


class Engine:
    """Calls changed() on a new state, ports_changed() on plugging, level(rms, peak) with dB pairs"""

    def __init__(self, settings, changed, ports_changed, level, recorded=None):
        """recorded(path, problem, job): a file is finished or recording failed"""
        Gst.init(None)
        self.recorded = recorded or (lambda _path, _problem, _job: None)
        self.rec, self.armed = None, False
        self.rec_name, self.rec_time = "", 0.0
        self.s = settings
        self.changed, self.ports_changed, self.level = changed, ports_changed, level
        self.state, self.error = STOPPED, ""
        self.wanted = False
        self.pipe = self.source = None
        self.tries = 0
        self.fade = 1.0
        self.signal, self._quiet = False, 0.0
        self.inputs, self.outputs = [], []
        self._timer = self._fader = self._look = self._late = self._clocks = 0
        self.apart, self._first = 0.0, None    # ms the clocks of input and output have run apart
        self.running = self.begun = False
        missing = [n for n in ("pulsesrc", "pulsesink", "level", "volume", "audiopanorama", "audioconvert", "tee", "queue",
                               "wavenc", "lamemp3enc", "filesink")
                   if not Gst.ElementFactory.find(n)]
        self.missing = missing
        self.noise = not missing and noise.load()
        self.provider = None if missing else Gst.DeviceProviderFactory.get_by_name("pulsedeviceprovider")
        calm_gstreamer()
        self._watch()

    # ------------------------------------------------------------ devices
    def _watch(self):
        if not self.provider:
            return
        bus = self.provider.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self._plugged)
        self.running = self.provider.start()
        self._read_ports()

    def _plugged(self, _bus, m):
        if m.type in (Gst.MessageType.DEVICE_ADDED, Gst.MessageType.DEVICE_REMOVED, Gst.MessageType.DEVICE_CHANGED):
            self._read_ports()
            if self.pipe and not self.find_input():
                self._close()                  # at once – never go on with another microphone
                self._wait()
            if not self._look:                 # several messages arrive per plug
                self._look = GLib.timeout_add(250, self._settle)

    def _read_ports(self):
        ports = [Port(d) for d in self.provider.get_devices()]
        self.inputs = [p for p in ports if not p.output and not p.monitor]
        self.outputs = [p for p in ports if p.output]

    def _settle(self):
        self._look = 0
        self._read_ports()
        if self.wanted and not self.pipe:
            self.tries = 0
            self._open()
        self.ports_changed()
        return False

    def _server_back(self):
        """The sound system was restarted – ask it again"""
        self._leave()
        self.running = self.provider.start()
        self._read_ports()

    def _leave(self):
        if self.provider and self.running:
            self.provider.stop()
        self.running = False

    def find_input(self):
        """The chosen input if it is there; without a choice the grabber found"""
        if self.s["input"]:
            return next((p for p in self.inputs if p.id == self.s["input"]), None)
        return best_input(self.inputs)

    def find_output(self):
        """None = the standard output of the system"""
        return next((p for p in self.outputs if p.id == self.s["output"]), None)

    # ------------------------------------------------------------ start, stop
    def play(self):
        self.wanted, self.tries = True, 0
        self._open()

    def stop(self):
        self.wanted = self.armed = False
        self._close()
        self._set(STOPPED)

    def restart(self):
        """After choosing another device or buffer"""
        if self.wanted:
            self._close()
            self.play()

    # ------------------------------------------------------------ recording
    def record(self, name):
        """Start recording; when nothing plays yet, playback is started first"""
        self.rec_name, self.armed = name, True
        if self.state == PLAYING:
            self._rec_open()
        elif not self.wanted:
            self.play()
        self.changed()

    def record_stop(self):
        self.armed = False
        self._rec_close()
        self.changed()

    def _rec_open(self):
        self.armed = False
        kind = self.s["format"]
        ending, folder, job = FORMATS[kind][0], self.s["folder"] or music_folder(), None
        if self.s["trim"]:                     # recorded as WAV first, so that MP3 is compressed only once
            path, raw = file_for(folder, self.rec_name, ending, _("Original"))
            job = {"target": path, "bitrate": int(kind[4:]) if ending == "mp3" else 0, "keep": self.s["original"], "split": self.s["result"] == "tracks"}
            kind = kind if ending == "wav" else "wav16"
        else:
            path = raw = file_for(folder, self.rec_name, ending)
        try:
            self.rec = Recorder(self.pipe, self.tee, raw, kind)
            self.rec.name, self.rec.job = os.path.basename(path), job
        except OSError as e:
            self.recorded(None, e.strerror or str(e), None)
        self.rec_time = 0.0
        self.changed()

    def _rec_close(self):
        rec, self.rec = self.rec, None
        if rec:
            rec.finish()
            if not rec.begun and not rec.error:
                return
            self.recorded(rec.path, rec.error or ("gaps" if rec.gaps else ""), rec.job)

    def rec_bytes(self):
        return int(self.rec_time * self.rec.rate) if self.rec else 0

    def quit(self):
        self.wanted = self.armed = False
        self._close()
        if self.provider:
            self.provider.get_bus().remove_signal_watch()
            self._leave()

    def _set(self, state, error=""):
        if (state, error) != (self.state, self.error):
            self.state, self.error = state, error
            self.changed()

    def _open(self):
        self._close()
        if self.missing:
            self.wanted = self.armed = False
            self._set(FAILED, "missing")
            return
        if not self.running:
            self._server_back()
        port = self.find_input()
        if not port:
            self._wait()
            return
        total, step = BUFFERS.get(self.s["buffer"], BUFFERS["normal"])
        make = Gst.ElementFactory.make
        less = "monterranoise" if self.noise else "identity"
        src, caps, self.gain, self.decode, self.pan, meter, self.tee, self.encode, self.vol, conv, sink = parts = (
            make("pulsesrc"), make("capsfilter"), make("volume"), make(less), make("audiopanorama"),
            make("level"), make("tee"), make(less), make("volume"), make("audioconvert"), make("pulsesink"))
        for e in (src, sink):
            e.set_property("client-name", "Monterra Analog Audio Recorder")
            e.set_property("buffer-time", total * 1000)
            e.set_property("latency-time", step * 1000)
        src.set_property("device", port.id)
        # Grabber and sound card each have a clock of their own, and no two run exactly alike. As a group both streams hang
        # on one clock and PipeWire evens out the difference all the time; else the sound breaks up after some minutes.
        group = "monterra-analog-%d" % os.getpid()
        # never let the sound system move the recording to another input when the grabber is pulled out
        src.set_property("stream-properties", Gst.Structure.new_from_string(
            'props,node.group=(string)"%s",'
            'node.dont-reconnect=(string)true,node.dont-fallback=(string)true,node.dont-move=(string)true,'
            'state.restore-target=(string)false,media.name=(string)"Monterra Analog Audio Recorder"' % group))
        out = self.find_output()
        if out:
            sink.set_property("device", out.id)
        sink.set_property("stream-properties", Gst.Structure.new_from_string(
            'props,node.group=(string)"%s",'
            'media.role=(string)music,media.name=(string)"Monterra Analog Audio Recorder",'
            'application.icon_name=(string)"monterra-analog-audio-recorder"' % group))
        caps.set_property("caps", Gst.Caps.from_string("audio/x-raw,format=F32LE,layout=interleaved,channels=2,rate=%d" % RATE))
        meter.set_property("interval", LEVEL_EVERY * Gst.MSECOND)
        meter.set_property("post-messages", True)
        self.pan.set_property("method", 1)     # turn one side down, leave the other alone
        self.pipe = Gst.Pipeline.new("monterra-analog-audio-recorder")
        for e in parts:
            self.pipe.add(e)
        for a, b in zip(parts, parts[1:]):
            a.link(b)
        self.source, self.sink, self.buffer = port, sink, total
        self.apart, self._first = 0.0, None
        self.fade = 0.0
        self.apply()
        bus = self.pipe.get_bus()
        bus.set_sync_handler(self._at_once)
        bus.add_signal_watch()
        bus.connect("message", self._message)
        self.begun = False
        self._late = GLib.timeout_add(START_S * 1000, self._no_answer)
        self.pipe.set_state(Gst.State.PLAYING)

    def _compare_first(self):
        self.tries = 0                         # it runs: a fault in some hours gets all its tries again
        self._compare()
        self._clocks = GLib.timeout_add_seconds(DRIFT_EVERY, self._compare)
        return False

    def _compare(self):
        """Safety net for sound systems that do not keep both streams on one clock (see group): when the clocks have run apart
        so far that the buffer is used up, the sound breaks up for minutes. The recording is not affected by that."""
        ours, theirs = self.pipe.get_clock(), self.sink.provide_clock()
        if not ours or not theirs:
            return True
        now = (theirs.get_internal_time() - ours.get_internal_time()) / 1e6
        if self._first is None:
            self._first = now
            return True
        self.apart = abs(now - self._first)
        if self.apart > self.buffer * DRIFT_MOST and not self.rec and not self.armed:
            self._clocks = 0
            self._renew()
            return False
        return True

    def _renew(self):
        """Begin playback anew, as short as possible"""
        print("clocks %.0f ms apart, playback begins anew" % self.apart)
        signal, quiet = self.signal, self._quiet
        self._open()
        self.signal, self._quiet = signal, quiet

    def _no_answer(self):
        """The sound system took the request but never delivered anything"""
        self._late, self.tries = 0, RETRIES    # another try would hang just the same
        self._failed("no answer")
        return False

    def _wait(self):
        """No grabber: go on by itself when it is back. Plugging is reported; asking anew every
        few seconds is for the case that the sound system itself was restarted."""
        self._set(WAITING)
        if not self._timer:
            self._timer = GLib.timeout_add(5000, self._retry)

    def _close(self):
        for t in ("_timer", "_fader", "_late", "_clocks"):
            if getattr(self, t):
                GLib.source_remove(getattr(self, t))
                setattr(self, t, 0)
        self._rec_close()
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            if self.begun:
                self.pipe.set_state(Gst.State.NULL)
            else:                              # a sound system that does not answer would hold up the window
                threading.Thread(target=self.pipe.set_state, args=(Gst.State.NULL,), daemon=True).start()
            self.pipe = self.source = None
        self.signal, self._quiet = False, 0.0
        self.level(None, None)

    # ------------------------------------------------------------ while playing
    def apply(self):
        """Take over input level, volume, balance and noise reduction"""
        if self.pipe:
            if self.noise:                     # cassettes are decoded before everything else, the output is encoded after the recording
                level = self.s["vu"] + DOLBY
                self.decode.set_property("level", level + self.s["nr_level"])
                self.decode.set_property("type", noise.TYPES.index(self.s["nr"]) if self.s["deck"] == "cassette" else 0)
                self.encode.set_property("level", level)
                self.encode.set_property("encode", True)
                self.encode.set_property("type", noise.TYPES.index(self.s["nr_out"]))
            self.gain.set_property("volume", 10 ** (self.s["gain"] / 20))
            v = 0.0 if self.s["mute"] else self.s["volume"] / 100
            self.vol.set_property("volume", v ** 3 * self.fade)     # like the volume of the desktop
            self.pan.set_property("panorama", self.s["balance"] / 100)

    def _fade_in(self):
        self.fade = min(1.0, self.fade + 0.02 / FADE)
        self.apply()
        if self.fade >= 1.0:
            self._fader = 0
            return False
        return True

    def _at_once(self, _bus, m, *_a):
        """In the thread that reports: an error while writing must not reach the playback"""
        rec = self.rec
        if m.type == Gst.MessageType.ERROR and rec and rec.owns(m.src):
            rec.fail(m.parse_error()[0].message)
        return Gst.BusSyncReply.PASS

    def _message(self, _bus, m):
        if not self.pipe:
            return
        if m.type == Gst.MessageType.ELEMENT:
            st = m.get_structure()
            if st and st.get_name() == "level":
                self._levels(list(st.get_value("rms")), list(st.get_value("peak")))
        elif m.type == Gst.MessageType.STATE_CHANGED and m.src == self.pipe:
            if m.parse_state_changed()[1] == Gst.State.PLAYING:
                if self._late:
                    GLib.source_remove(self._late)
                    self._late = 0
                self.begun = True
                if not self._clocks:
                    self._clocks = GLib.timeout_add_seconds(DRIFT_WAIT, self._compare_first)
                self._set(PLAYING)
                if self.armed:
                    self._rec_open()
                if self.fade < 1.0 and not self._fader:
                    self._fader = GLib.timeout_add(20, self._fade_in)
        elif m.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            text = m.parse_error()[0].message if m.type == Gst.MessageType.ERROR else ""
            if m.src.get_name().startswith("filesink"):          # only the recording is concerned
                if self.rec and self.rec.dead:
                    self.record_stop()
                return
            self._failed(text)
        elif m.type == Gst.MessageType.CLOCK_LOST:
            self.pipe.set_state(Gst.State.PAUSED)
            self.pipe.set_state(Gst.State.PLAYING)

    def _failed(self, text):
        self._close()
        if self.wanted and self.tries < RETRIES:
            self.tries += 1
            self._timer = GLib.timeout_add(700 * self.tries, self._retry)
        else:
            self.wanted = self.armed = False
            self._set(FAILED, text or "?")

    def _retry(self):
        self._timer = 0
        self._leave()
        self._open()
        self.ports_changed()
        return False

    def _levels(self, rms, peak):
        if self.rec:
            self.rec_time += LEVEL_EVERY / 1000
            if self.rec.kind.startswith("wav") and self.rec_bytes() > WAV_LIMIT:
                self._rec_close()
                self._rec_open()
        loud = max(peak) > SIGNAL_DB
        self._quiet = 0.0 if loud else self._quiet + LEVEL_EVERY / 1000
        if loud != self.signal and (loud or self._quiet > SIGNAL_HOLD):
            self.signal = loud
            self.changed()
        self.level(rms, peak)
        if self.apart > self.buffer * DRIFT_CALM and self._quiet > 0.3 and not self.rec and not self.armed:
            GLib.idle_add(self._renew_calmly)

    def _renew_calmly(self):
        if self.pipe and self.apart > self.buffer * DRIFT_CALM and not self.rec:
            self._renew()
        return False
