#!/usr/bin/python3
"""The full-screen window. It shows this machine's own page and nothing else."""
import os, time, urllib.request
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gtk, WebKit2

URL = "http://127.0.0.1:8044/"
for _ in range(240):
    try:
        urllib.request.urlopen(URL, timeout=2).close()
        break
    except OSError:
        time.sleep(0.25)
w = Gtk.Window()
v = WebKit2.WebView()
v.get_settings().set_enable_back_forward_navigation_gestures(False)
v.connect("context-menu", lambda *a: True)


def only_ours(view, d, kind):
    if kind in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION) and not d.get_navigation_action().get_request().get_uri().startswith((URL, "about:")):
        d.ignore()
        return True
    return False


v.connect("decide-policy", only_ours)
v.connect("web-process-terminated", lambda *a: v.load_uri(URL))
w.add(v)
w.fullscreen()
w.connect("destroy", Gtk.main_quit)
v.load_uri(URL)
if os.environ.get("GDK_BACKEND") == "x11":      # safe graphics: nothing there places windows or hands out the keyboard
    m = Gdk.Display.get_default().get_monitor(0).get_geometry()
    w.set_decorated(False)
    w.move(0, 0)
    w.set_default_size(m.width, m.height)

    def shown(*a):
        w.get_window().set_cursor(Gdk.Cursor.new_for_display(Gdk.Display.get_default(), Gdk.CursorType.LEFT_PTR))
        w.get_window().focus(0)
    w.connect("map-event", shown)
w.show_all()
Gtk.main()
