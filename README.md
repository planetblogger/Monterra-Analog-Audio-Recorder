# Monterra Analog Audio Recorder

> **Deutsch:** [README.de.md](README.de.md)

Plays the sound of a USB audio grabber through the sound card and shows what used to stand on the shelf: record player, cassette deck or tape machine with two VU meters. For **Linux Mint 27 / Cinnamon (Wayland)**, in the look of the Monterra family.

![Monterra Analog Audio Recorder](previews/monterra-analog-audio-recorder.jpg)

> **Only for Linux Mint 27 Cinnamon (Wayland).** All apps of the Monterra series are developed and optimised exclusively for Linux Mint 27 Cinnamon (Wayland). There is no X11 support any more.

| Cassettes with noise reduction | Reel to reel |
|---|---|
| ![Cassettes with noise reduction](previews/cassette.jpg) | ![Reel to reel](previews/tape.jpg) |
| **Single tracks** | **Choose the album** |
| ![From the side of a record to single tracks](previews/tracks.jpg) | ![Choose the album](previews/albums.jpg) |
| **Settings** | |
| ![Settings](previews/settings.jpg) | |

## Features

- **Playback:** the USB grabber is found by itself, also after unplugging and plugging in. While it is gone there is silence; the program never switches to a microphone. Other inputs and outputs can be chosen.
- **VU meters** as slow as real instruments (99% after 0.3 s), PEAK lamp, three light colours, adjustable 0 VU.
- **Three devices:** the arm goes down when music arrives and lifts after 10 s of silence. Speed (33/45) and size of the record (30/17 cm) are chosen on the device, and the arm follows. The length of the tape can be chosen for cassettes (C46 to C120) and reels (270 to 730 m). Record and tapes turn as long as playback is on; the counter shows the playing time and is set to zero with RESET.
- **Noise reduction for cassettes:** the keys OFF, B and C on the cassette deck decode recordings made with Dolby B or C, for playback and in the recorded file. The other way round the output can be encoded, for recording onto a cassette with a connected deck (settings).
- **Recording** to WAV (16/24 bit) or MP3 (192/320 kbit/s) while the music plays on. Screensaver and lock screen stay off as long as a recording runs. Input level and balance affect the file, the volume does not. A WAV recording begins a new file before 4 GB.
- **Single tracks:** after the recording every track becomes a file of its own, trimmed at both ends, with number, title, artist, album and cover. For this the program loads the track list of the album together with the cover and lays the known lengths over the recording; quiet passages are not mistaken for gaps, and the side of the record is recognised by itself. Where tracks run into each other they are separated by length and the place is reported. Without a fitting track list the program separates by silence, without titles.
- **Cut again:** `monterra-analog-audio-recorder --cut "… (Original).wav" "Artist" "Album"` separates a kept recording once more; the original is only read.
- **Fades:** every track begins with a fade-in and ends with a fade-out of 1 second. Where there is room they lie in the gap beside the music, so that the first and last note stay whole; where tracks run into each other there are none.
- **Or one file:** here too every track is trimmed on its own, all of them then follow each other in one file. The uncut recording stays beside it as “(Original)” if wanted. Without a track list, pieces under 20 s and gaps under 1.5 s are not separated.
- **Metadata:** artist, album, title and cover are inside the MP3 or WAV file after the recording. What is typed in when the recording ends counts. Not every program shows them for WAV, so the cover also lies beside it as a picture.
- **Covers from the internet:** type artist and album, the search runs in the background and the picture appears on the device. “Choose …” or a click on the cover opens a list of all albums found, with cover, artist, year and kind, so you can take the right one; its track list comes with it. The cover stays for every recording until you look for a new one and it is found, also after the next start; the small × on the picture takes it away.

## Installation

```bash
bash install.sh
```

Everything goes to your home folder; only missing packages are installed with your password. In the terminal: `bash install.sh --text`. Remove: `bash install.sh --remove` (recordings stay). You will find it in the menu under **Sound & Video**.

Packages: `python3-gi python3-gi-cairo gir1.2-gtk-3.0 librsvg2-common gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good`

## Keys

Space play/stop · R record · + / − volume · M mute · 1 2 3 device · F9 only the device · F11 full screen

## Good to know

- Switch Dolby on in the computer **or** in the cassette deck, never in both. For the noise reduction to work properly set the input level so that loud passages reach about 0 VU; fine adjustment in the settings.
- Type S is not decoded, its exact control curves are not public. According to the patent such cassettes sound acceptable with B. HX Pro only works in the deck while recording, there is nothing to do for playback.
- The noise reduction is modelled on published circuits and calibrated with data sheets (`tests/test_noise.py`). Dolby is a trademark of Dolby Laboratories; the program is neither made nor approved by them.
- A record player without a built-in preamplifier needs a phono preamplifier before the grabber.
- If the sound drops out: Settings → Delay → “Safe”.
- Music is not recognised automatically. For cover and track list only artist and album are sent to [MusicBrainz](https://musicbrainz.org) and the [Cover Art Archive](https://coverartarchive.org); it can be switched off. Covers belong to their owners.

## Tests

`python3 tests/test_noise.py`, `python3 tests/test_sound.py`, `python3 tests/test_trim.py`, `python3 tests/test_tracks.py` (no sound card needed, but `ffmpeg` and `python3-numpy`)

## The Monterra series

One look for the whole desktop. The other apps of the series:

| App | What it is |
|---|---|
| **[Monterra](https://github.com/planetblogger/Monterra)** | The theme itself: light and dark, dock, menu bar, 13 accent colours, icons and wallpapers |
| **[Monterra Files](https://github.com/planetblogger/Monterra-Files)** | File manager with five views, quick preview, two panes and tags |
| **[Monterra AVision Center](https://github.com/planetblogger/Monterra-AVision-Center)** | Media centre for pictures, videos, music, web radio, IPTV, YouTube and media libraries |
| **[Monterra Disc Player](https://github.com/planetblogger/Monterra-Disc-Player)** | DVD and Blu-ray player with disc menus |
| **[Monterra Extension Suite](https://github.com/planetblogger/Monterra-Extension-Suite)** | Five desktop widgets: Weather, To-Do, Notes, Clock, Media Reminder |
| **[Monterra Wallpaper Pack (4-Seasons)](https://github.com/planetblogger/Monterra-Wallpaper-Pack-4-Seasons)** | Eight 4K wallpapers with gentle motion, also for lock and login screen |
| **[Monterra Cleaner](https://github.com/planetblogger/Monterra-Cleaner)** | Safely removes what programs leave behind |

![The Monterra series](previews/monterra-series.jpg)

## Licence

GPL-3.0-or-later. Interface icons: [Phosphor](https://phosphoricons.com) (MIT). Developed with the help of AI.
