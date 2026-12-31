#!/usr/bin/python3
"""QTARS on the stick: the tests run here as root; the window (window.py) runs as an ordinary user."""
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qtars.box import Box
from qtars.server import make
from qtars.session import Session
from qtars.store import Store

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "VERSION")) as f:
    version = f.read().strip()
make(Session(Box(), Store(), version), off=lambda: subprocess.Popen(["systemctl", "poweroff"])).serve_forever()
