#!/bin/sh
# SUPER+SHIFT+d calendar panel - lives here because dragonfruit 0.18 rejects config values over 255 bytes
exec /home/cathaysia/.config/yambar/scripts/panel.py calendar foot -o pad=11x11 --app-id=panel-calendar --window-size-chars=20x8 sh -c 'cal --color=always | head -c -1; tput civis; exec cat'
