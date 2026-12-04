#!/bin/bash
Xvfb :1 -screen 0 1366x860x24 &
export DISPLAY=:1
fluxbox &
x11vnc -display :1 -nopw -listen localhost -xkb -forever &
websockify --web=/usr/share/novnc/ 10000 localhost:5900 &
sleep 2
python3 app.py
