#!/usr/bin/env bash
# Monterra Analog Audio Recorder – installer (no root rights needed)
#   bash install.sh             graphical installer (falls back to the terminal)
#   bash install.sh --text      install in the terminal
#   bash install.sh --remove    remove program, settings and cover cache; recordings stay
#   options: --lang=de|en|es
set -u

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$HOME/.local/share/monterra-analog-audio-recorder"
PACKAGES="python3-gi python3-gi-cairo gir1.2-gtk-3.0 librsvg2-common gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good"
BIN="$HOME/.local/bin/monterra-analog-audio-recorder"
DESKTOP="$HOME/.local/share/applications/monterra-analog-audio-recorder.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/monterra-analog-audio-recorder.svg"
MODE=install; TEXT=0; L="${LANG:-en}"

for a in "$@"; do
  case "$a" in
    --remove|--uninstall) MODE=remove ;;
    --text|--yes|-y) TEXT=1 ;;
    --lang=*) L="${a#*=}" ;;
    --help|-h) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done

case "${L:0:2}" in
de)
  T_ROOT="Bitte ohne sudo starten – Monterra Analog Audio Recorder wird nur für dein Benutzerkonto installiert."
  T_MISSING="Es fehlen Pakete. Installiert wird mit:"
  T_DONE="Fertig. Monterra Analog Audio Recorder steht im Menü unter Unterhaltungsmedien."
  T_REMOVED="Monterra Analog Audio Recorder wurde entfernt. Deine Aufnahmen bleiben erhalten."
  T_ASK="Jetzt installieren? [J/n] "
  T_WAYLAND="Monterra Analog Audio Recorder ist für die Wayland-Sitzung gemacht. Bitte abmelden, im Anmeldebildschirm „Cinnamon (Wayland)“ wählen und erneut starten."
  T_FAIL="Die Installation ist fehlgeschlagen." ;;
es)
  T_ROOT="Inícialo sin sudo: Monterra Analog Audio Recorder se instala solo para tu usuario."
  T_MISSING="Faltan paquetes. Se instalan con:"
  T_DONE="Listo. Monterra Analog Audio Recorder está en el menú, en Sonido y vídeo."
  T_REMOVED="Monterra Analog Audio Recorder se ha eliminado. Tus grabaciones se conservan."
  T_ASK="¿Instalar ahora? [S/n] "
  T_WAYLAND="Monterra Analog Audio Recorder está hecho para la sesión Wayland. Cierra la sesión, elige «Cinnamon (Wayland)» e inícialo de nuevo."
  T_FAIL="La instalación ha fallado." ;;
*)
  T_ROOT="Please start without sudo – Monterra Analog Audio Recorder is installed for your user account only."
  T_MISSING="Packages are missing. They are installed with:"
  T_DONE="Done. You will find Monterra Analog Audio Recorder in the menu under Sound & Video."
  T_REMOVED="Monterra Analog Audio Recorder has been removed. Your recordings stay."
  T_ASK="Install now? [Y/n] "
  T_WAYLAND="Monterra Analog Audio Recorder is made for the Wayland session. Please log out, choose “Cinnamon (Wayland)” on the login screen and start again."
  T_FAIL="The installation failed." ;;
esac

if [ "$(id -u)" -eq 0 ]; then echo "$T_ROOT"; exit 1; fi

refresh() {
  update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1
  gtk-update-icon-cache -q -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1
}

# version 1.0 was called “Monterra Analog”: take its settings over, remove the rest
old_name() {
  local old=monterra-analog conf="${XDG_CONFIG_HOME:-$HOME/.config}"
  [ -d "$conf/$old" ] && [ ! -e "$conf/$old-audio-recorder" ] && mv "$conf/$old" "$conf/$old-audio-recorder"
  rm -rf "$HOME/.local/share/$old" "$HOME/.local/share/$old.new" "${conf:?}/$old" "${XDG_CACHE_HOME:-$HOME/.cache}/$old"
  rm -f "$HOME/.local/bin/$old" "$HOME/.local/share/applications/$old.desktop" \
        "$HOME/.local/share/icons/hicolor/scalable/apps/$old.svg"
}

if [ "$MODE" = remove ]; then
  old_name
  rm -rf "$APP_DIR" "$APP_DIR.new" "${XDG_CONFIG_HOME:-$HOME/.config}/monterra-analog-audio-recorder" "${XDG_CACHE_HOME:-$HOME/.cache}/monterra-analog-audio-recorder"
  rm -f "$BIN" "$DESKTOP" "$ICON"
  refresh
  echo "✓ $T_REMOVED"
  exit 0
fi

if [ -z "${WAYLAND_DISPLAY:-}" ] && [ "${XDG_SESSION_TYPE:-}" != wayland ] && [ "${MONTERRA_SKIP_CHECK:-0}" != 1 ]; then
  echo "$T_WAYLAND"
  [ -n "${DISPLAY:-}" ] && notify-send -i dialog-information "Monterra Analog Audio Recorder" "$T_WAYLAND" 2>/dev/null
  exit 1
fi

ready() {
  /usr/bin/python3 - >/dev/null 2>&1 <<'EOF'
import sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gst", "1.0")
from gi.repository import GdkPixbuf, Gst, Gtk
gi.require_foreign("cairo")
Gst.init(None)
need = "pulsesrc pulsesink level audiopanorama wavenc lamemp3enc volume audioconvert wavparse audiocheblimit".split()
svg = any("svg" in f.get_name() for f in GdkPixbuf.Pixbuf.get_formats())
sys.exit(not (svg and all(Gst.ElementFactory.find(n) for n in need)))
EOF
}

if ! ready; then
  echo "$T_MISSING"
  echo "  sudo apt install $PACKAGES"
  if [ -t 0 ]; then
    printf '%s' "$T_ASK"
    read -r answer
    case "$answer" in [nN]*) exit 1 ;; esac
    # shellcheck disable=SC2086
    sudo apt-get install -y $PACKAGES
  elif [ -n "${WAYLAND_DISPLAY:-}" ]; then
    # shellcheck disable=SC2086
    pkexec apt-get install -y $PACKAGES
  fi
  if ! ready; then echo "✗ $T_FAIL"; exit 1; fi
fi

if [ "$TEXT" = 0 ] && [ -n "${WAYLAND_DISPLAY:-}" ]; then
  exec /usr/bin/python3 "$SRC/installer.py"
fi

# build the new version next to the old one, then swap – a running program is not disturbed
NEW="$APP_DIR.new"
rm -rf "$NEW"
if ! { mkdir -p "$NEW" "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$(dirname "$ICON")" &&
       cp -r "$SRC/monterra_analog" "$SRC/icons" "$SRC/assets" "$SRC/monterra-analog-audio-recorder.py" "$SRC/installer.py" \
             "$SRC/install.sh" "$SRC/LICENSE" "$NEW/"; }; then
  echo "✗ $T_FAIL"; rm -rf "$NEW"; exit 1
fi
rm -rf "$NEW/monterra_analog/__pycache__"
if [ "$SRC" != "$APP_DIR" ]; then
  rm -rf "$APP_DIR"
  mv "$NEW" "$APP_DIR" || { echo "✗ $T_FAIL"; exit 1; }
else
  rm -rf "$NEW"
fi
old_name
cp "$APP_DIR/icons/monterra-analog-audio-recorder.svg" "$ICON"
cat > "$BIN" <<EOF
#!/bin/sh
exec /usr/bin/python3 "$APP_DIR/monterra-analog-audio-recorder.py" "\$@"
EOF
chmod +x "$BIN"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Monterra Analog Audio Recorder
GenericName=Record, Cassette and Tape Player
GenericName[de]=Schallplatten-, Kassetten- und Tonbandwiedergabe
GenericName[es]=Reproductor de vinilos, casetes y cintas
Comment=Play and record a USB audio grabber
Comment[de]=USB-Audio-Grabber wiedergeben und aufnehmen
Comment[es]=Reproduce y graba una capturadora de audio USB
Exec="$BIN"
TryExec=$BIN
Icon=monterra-analog-audio-recorder
Terminal=false
StartupNotify=true
StartupWMClass=monterra-analog-audio-recorder
Categories=GTK;AudioVideo;Audio;Recorder;
Keywords=vinyl;record;cassette;tape;grabber;VU;Schallplatte;Kassette;Tonband;Aufnahme;vinilo;casete;cinta;
EOF
refresh
echo "✓ $T_DONE"
exit 0
