#!/bin/bash
Xvfb :1 -screen 0 1160x750x16 &
export DISPLAY=:1
x11vnc -display :1 -nopw -listen localhost -xkb -forever -shared -ncache 10 -defer 30 &
websockify --web=/usr/share/novnc/ 10000 localhost:5900 &
sleep 1
python3 app.py
