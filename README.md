# Luminance 2

Philips Hue control for Linux: command line and GTK 4 window.
Needs a square (v2) Bridge or Bridge Pro; the round first-generation bridge is not supported.

![Screenshot of UI](https://raw.githubusercontent.com/craigcabrey/luminance/master/screenshot.png)

## Install
The command line has no dependencies:

    pipx install .
    luminance setup            # or: luminance setup --host 192.168.1.50

For the window you also need GTK 4.10+, libadwaita 1.4+ and PyGObject. With pip, PyGObject
is compiled, so install your distro's GObject-introspection, cairo and Python 3.14
development packages first, then:

    pipx install --force '.[gui]'

## Use

    luminance                                  # window
    luminance list
    luminance toggle kitchen
    luminance set "desk lamp" -b 40 -k 2700
    luminance set office -c '#ff8800'
    luminance scene relax --room bedroom

Settings live in `~/.config/luminance/config.json`. It holds your bridge key, so keep it private.
The bridge's certificate is pinned at first pairing.

## Test

    python3.14 -m unittest discover tests

GPL-2.0-or-later.

Copyright (C) 2016 Craig Cabrey
Modified in December 2026: rewritten for Hue API v2 and GTK 4.
