# Monterra Analog Audio Recorder

> **English:** [README.md](README.md)

Gibt den Ton eines USB-Audio-Grabbers über die Soundkarte wieder und zeigt dabei, was früher im Regal stand: Plattenspieler, Kassettendeck oder Tonbandmaschine mit zwei VU-Metern. Für **Linux Mint 27 / Cinnamon (Wayland)**, im Look der Monterra-Reihe.

![Monterra Analog Audio Recorder](previews/monterra-analog-audio-recorder.jpg)

> **Nur für Linux Mint 27 Cinnamon (Wayland).** Alle Apps der Monterra-Serie sind ausschließlich für Linux Mint 27 Cinnamon (Wayland) entwickelt und optimiert. Es gibt keinen X11-Support mehr.

| Kassetten mit Rauschunterdrückung | Tonband |
|---|---|
| ![Kassetten mit Rauschunterdrückung](previews/cassette.jpg) | ![Tonband](previews/tape.jpg) |
| **Einzelne Tracks** | **Album auswählen** |
| ![Von der Plattenseite zu einzelnen Tracks](previews/tracks.jpg) | ![Album auswählen](previews/albums.jpg) |
| **Einstellungen** | |
| ![Einstellungen](previews/settings.jpg) | |

## Funktionen

- **Wiedergabe:** Der USB-Grabber wird von selbst gefunden, auch nach dem Aus- und Einstecken. Ist er weg, bleibt es still; auf ein Mikrofon wird nie ausgewichen. Andere Ein- und Ausgänge sind wählbar.
- **VU-Meter** mit der Trägheit echter Instrumente (99 % nach 0,3 s), PEAK-Lampe, drei Lichtfarben, 0 VU einstellbar.
- **Drei Geräte:** Der Tonarm senkt sich, sobald Musik kommt, und hebt sich nach 10 s Stille. Tempo (33/45) und Plattengröße (30/17 cm) sind am Gerät wählbar, der Arm richtet sich danach. Bei Kassette (C46 bis C120) und Tonband (270 bis 730 m) ist die Bandlänge wählbar. Platte und Bänder drehen sich, solange die Wiedergabe läuft; das Zählwerk zeigt die Spielzeit und lässt sich mit RESET auf null stellen.
- **Rauschunterdrückung für Kassetten:** Die Tasten OFF, B und C am Kassettendeck dekodieren Aufnahmen mit Dolby B oder C, bei der Wiedergabe und in der aufgenommenen Datei. Umgekehrt lässt sich der Ausgang kodieren, um mit einem angeschlossenen Deck auf Kassette zu überspielen (Einstellungen).
- **Aufnahme** als WAV (16/24 Bit) oder MP3 (192/320 kbit/s), während die Musik weiterläuft. Solange aufgenommen wird, bleiben Bildschirmschoner und Sperrbildschirm aus. Eingangspegel und Balance wirken auf die Datei, die Lautstärke nicht. Vor 4 GB beginnt bei WAV eine neue Datei.
- **Einzelne Tracks:** Nach der Aufnahme wird jeder Track eine eigene Datei, am Anfang und Ende beschnitten, mit Nummer, Titel, Interpret, Album und Cover. Dafür lädt das Programm zusammen mit dem Cover die Titelliste des Albums und legt die bekannten Längen über die Aufnahme; so werden leise Passagen nicht mit Pausen verwechselt, und die Plattenseite wird von selbst erkannt. Gehen Stücke ineinander über, wird nach der Länge getrennt und die Stelle gemeldet. Ohne passende Titelliste trennt das Programm nach der Stille, ohne Titel.
- **Noch einmal schneiden:** `monterra-analog-audio-recorder --cut "… (Original).wav" "Interpret" "Album"` trennt eine behaltene Aufnahme erneut; das Original wird nur gelesen.
- **Blenden:** Jeder Track beginnt mit einer Einblendung und endet mit einer Ausblendung von 1 Sekunde. Sie liegen möglichst in der Pause neben der Musik, damit der erste und letzte Ton erhalten bleibt; an nahtlosen Übergängen gibt es keine.
- **Oder eine Datei:** Auch hier wird jeder Track für sich beschnitten, alle liegen dann hintereinander in einer Datei. Die ungeschnittene Aufnahme bleibt als „(Original)“ daneben, wenn gewünscht. Ohne Titelliste werden Stücke unter 20 s und Pausen unter 1,5 s nicht getrennt.
- **Metadaten:** Interpret, Album, Titel und Cover stehen nach der Aufnahme in der MP3- oder WAV-Datei. Es zählt, was beim Beenden eingetragen ist. Nicht jedes Programm zeigt sie bei WAV an, deshalb liegt das Cover dort zusätzlich als Bild daneben.
- **Cover aus dem Internet:** Interpret und Album eintragen, die Suche läuft im Hintergrund, und das Bild erscheint auf dem Gerät. „Auswählen …“ oder ein Klick auf das Cover öffnet eine Liste aller gefundenen Alben mit Cover, Interpret, Jahr und Art; dort wählst du das richtige, die Titelliste kommt gleich mit. Das Cover gilt für jede Aufnahme, bis du ein neues suchst und es gefunden wird, auch nach dem nächsten Start; das kleine × auf dem Bild nimmt es weg.

## Installation

```bash
bash install.sh
```

Alles landet im Benutzerordner; nur fehlende Pakete werden mit Passwort installiert. Im Terminal: `bash install.sh --text`. Entfernen: `bash install.sh --remove` (Aufnahmen bleiben). Danach steht es im Menü unter **Unterhaltungsmedien**.

Pakete: `python3-gi python3-gi-cairo gir1.2-gtk-3.0 librsvg2-common gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good`

## Tasten

Leertaste Wiedergabe/Stopp · R Aufnahme · + / − Lautstärke · M Stumm · 1 2 3 Gerät · F9 nur das Gerät · F11 Vollbild

## Gut zu wissen

- Dolby nur am Computer **oder** am Kassettendeck einschalten, nie an beiden. Damit die Rauschunterdrückung richtig greift, den Eingangspegel so einstellen, dass laute Stellen etwa 0 VU erreichen; Feinabgleich in den Einstellungen.
- Typ S wird nicht dekodiert, seine genauen Kennlinien sind nicht öffentlich. Laut Patentschrift klingen solche Kassetten mit B annehmbar. HX Pro wirkt nur beim Aufnehmen im Deck, bei der Wiedergabe ist nichts zu tun.
- Die Rauschunterdrückung ist ein Nachbau nach veröffentlichten Schaltungen, geeicht an Datenblättern (`tests/test_noise.py`). Dolby ist eine Marke der Dolby Laboratories; das Programm stammt nicht von ihnen und ist nicht von ihnen geprüft.
- Ein Plattenspieler ohne eingebauten Vorverstärker braucht einen Phono-Vorverstärker vor dem Grabber.
- Bei Aussetzern: Einstellungen → Verzögerung → „Sicher“.
- Musik wird nicht automatisch erkannt. Für Cover und Titelliste gehen nur Interpret und Album an [MusicBrainz](https://musicbrainz.org) und das [Cover Art Archive](https://coverartarchive.org); sie lässt sich abschalten. Für die Cover gelten die Rechte ihrer Inhaber.

## Tests

`python3 tests/test_noise.py`, `python3 tests/test_sound.py`, `python3 tests/test_trim.py`, `python3 tests/test_tracks.py` (ohne Soundkarte; brauchen `ffmpeg` und `python3-numpy`)

## Die Monterra-Serie

Ein Look für den ganzen Desktop. Die anderen Apps der Serie:

| App | Was es ist |
|---|---|
| **[Monterra](https://github.com/planetblogger/Monterra)** | Das Theme selbst: hell und dunkel, Dock, Menüleiste, 13 Akzentfarben, Symbole und Hintergründe |
| **[Monterra Files](https://github.com/planetblogger/Monterra-Files)** | Dateimanager mit fünf Ansichten, Schnellvorschau, zwei Bereichen und Tags |
| **[Monterra AVision Center](https://github.com/planetblogger/Monterra-AVision-Center)** | Medienzentrale für Bilder, Videos, Musik, Webradio, IPTV, YouTube und Mediatheken |
| **[Monterra Disc Player](https://github.com/planetblogger/Monterra-Disc-Player)** | DVD- und Blu-ray-Player mit Disc-Menüs |
| **[Monterra Extension Suite](https://github.com/planetblogger/Monterra-Extension-Suite)** | Fünf Schreibtisch-Widgets: Wetter, To-Do, Notizen, Uhr, Media Reminder |
| **[Monterra Wallpaper Pack (4-Seasons)](https://github.com/planetblogger/Monterra-Wallpaper-Pack-4-Seasons)** | Acht 4K-Hintergründe mit ruhiger Bewegung, auch für Sperr- und Anmeldebildschirm |
| **[Monterra Cleaner](https://github.com/planetblogger/Monterra-Cleaner)** | Entfernt gefahrlos, was Programme zurücklassen |

![Die Monterra-Serie](previews/monterra-series.jpg)

## Lizenz

GPL-3.0-or-later. Symbole der Oberfläche: [Phosphor](https://phosphoricons.com) (MIT). Entwickelt mit Unterstützung von KI.
