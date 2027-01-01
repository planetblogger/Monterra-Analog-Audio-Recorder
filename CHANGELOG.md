# Changelog

## 1.9.1 – 2026-12-31
- Remove the cover directly: a small × on the picture takes it away, also in the middle of a recording. A search that is still running does not bring it back
- Fixed: “gst_caps_append: assertion 'GST_IS_CAPS (caps2)' failed” in the terminal at the start. GStreamer reported sound formats of an output that it does not know (such as DTS-HD or TrueHD over HDMI); playback and recordings were never affected

## 1.9 – 2026-12-31
- Choose the right album from a list: “Choose …” or a click on the cover opens a window with all albums found – cover, title, artist, year and kind (album, single, live, compilation …). The album you take brings its cover, artist, title and track list, also in the middle of a recording. The search can be changed in the window; it replaces the button “Another”
- “Remove cover” is in the same window
- Fixed: when the program was ended from outside while a dialog was open, it went on running

## 1.8 – 2026-12-28
- A cover that was found stays for every recording until you look for another one and it is found – also when the fields are emptied, when a search finds nothing or the server does not answer, and after the next start. “Remove” takes it away
- New program icon: a large cassette with the Monterra sign on the badge

## 1.7.4 – 2026-12-27
- Cassette and tape turn as soon as playback is on, like the record – before, they stood still until music arrived

## 1.7.3 – 2026-12-27
- First public version
- Fixed: in rare cases the last moments of a recording were lost when it was stopped, short ones could be empty – they were still waiting in a buffer
- Fixed: when `--cut` found nothing to cut, the result was only a link to the kept original, and the tags were written into the original. Now it is a copy, and the original is never touched
- Fixed: after three short faults of the sound system, however far apart, playback did not start again by itself
- Fixed: with cutting switched off, a finished recording without an artist did not say so; a picture that could not be saved no longer keeps the tags out of the file
- Fixed: a recording that was stopped before any sound arrived left an empty file and a misleading message
- Whole program checked, leftovers removed; separating without a track list takes less time

## 1.7.2 – 2026-12-27
- Recordings no longer lack the artist when only the album was typed: the artist found with it is filled in, and a finished recording without an artist says so

## 1.7.1 – 2026-12-27
- Fixed: the first track still was not trimmed when the recording began with the needle in the air. It is calmer there than in the groove, so the noise of the groove was taken for music. Now even stretches without any tone are recognised as noise of the groove
- No screensaver, no lock screen and no switched off screen while recording

## 1.7 – 2026-12-27
- Cassette deck with noise reduction: keys OFF, B and C decode cassettes recorded with Dolby B or C; playback and recordings then have less hiss. Fine adjustment of the level in the settings
- The output can be encoded with Dolby B or C, for recording onto a cassette with a connected deck
- The noise reduction is a small sound element of its own, written in C (`native/noise.c`, 64-bit PC built in, `tools/build_noise.sh` builds it anew)

## 1.6 – 2026-12-27
- Reset key beside the counter of all three devices
- Cassettes C46, C60, C90 and C120: playing time, printed label and amount of tape follow the length
- Reels with 270, 360, 540 and 730 m of tape: playing time and size of the reels follow the length
- Fixed: the first track was not trimmed when the needle made noise for longer than half a second, bumped twice or the lead-in groove crackled; the same for the last track when the arm was lifted
- `--cut FILE [ARTIST ALBUM]` separates a kept original once more

## 1.5 – 2026-12-27
- Record player: at 45 rpm the arm moves faster towards the label. A new switch for the size of the record (30 or 17 cm) puts on an LP or a single, and the arm sets down on its edge; before the record is changed the arm goes back
- Every recognised track is trimmed on its own, also when all tracks stay in one file; the setting for silence between two pieces is gone

## 1.4 – 2026-12-27
- Every trimmed track begins with a fade-in and ends with a fade-out of one second. The fades lie in the gap beside the music where there is room; where two tracks run into each other there is none
- Fixed: strong distortion after some minutes of playback. Grabber and sound card have clocks of their own; both streams now hang on one clock, and as a safety net the program compares the clocks itself. Recordings were not affected

## 1.3 – 2026-12-26
- Recordings are separated into single tracks with number, title, artist, album and cover, with the help of the album's track list (MusicBrainz); places that could only be calculated are named. One file with silence between the pieces is still possible
- Fixed: in recordings of a whole side the level of the noise could be taken from the music, so that gaps were missed

## 1.2 – 2026-12-26
- Recordings are cut by themselves: noise and needle sounds at both ends go, gaps between two pieces become real silence (length adjustable)
- The uncut original can be kept beside it; everything can be switched off

## 1.1 – 2026-12-26
- New field “Title”; it is written into the recording and the file name
- WAV files now also hold artist, album, title and cover (INFO and ID3); the picture still lies beside them
- Says so when the sound system does not answer, instead of showing “Stopped”
- A recording is also finished properly when the program is ended from outside

## 1.0.2 – 2026-12-26
- Cover search: a refused or slow answer no longer ends the search with “No connection”; it is tried again, broken pictures are skipped
- “Server is busy” and “No connection” are told apart, with the reason as a tooltip and a button to try again
- `--cover ARTIST ALBUM` shows every step of the search in the terminal

## 1.0.1 – 2026-12-26
- New name: Monterra Analog Audio Recorder (was Monterra Analog); the installer takes over the settings

## 1.0 – 2026-12-26
- First version: record player, cassette deck and tape machine with VU meters, USB audio grabber to sound card
- Recording to WAV (16/24 bit) or MP3 (192/320 kbit/s) during playback
- Cover search on the internet in the background
- German, English, Spanish; graphical installer; Wayland only
