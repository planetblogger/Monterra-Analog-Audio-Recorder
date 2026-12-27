#!/usr/bin/env bash
# Builds the noise reduction element; needs gcc and libgstreamer-plugins-base1.0-dev
cd "$(dirname "$0")/../monterra_analog/native" &&
mkdir -p "$(uname -m)" && gcc -O2 -Wall -Wextra -Wno-unused-parameter -shared -fPIC -fvisibility=default -o "$(uname -m)/libmonterranoise.so" noise.c \
  $(pkg-config --cflags gstreamer-audio-1.0) -lgstaudio-1.0 -lgstbase-1.0 -lgstreamer-1.0 -lgobject-2.0 -lglib-2.0 -lm -Wl,--as-needed -s
