#!/bin/sh
# The screen: sound, then one full-screen window. With a graphics driver under cage; without one (safe graphics, or a card
# Linux doesn't know) the classic screen server draws into the picture the BIOS left, all by the processor.
export HOME=/home/qtars XDG_RUNTIME_DIR=/run/qtars-user LIBSEAT_BACKEND=seatd NO_AT_BRIDGE=1 LANG=C.UTF-8
if grep -qw nomodeset /proc/cmdline || ! ls /dev/dri/renderD* >/dev/null 2>&1; then
  export WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_DISABLE_DMABUF_RENDERER=1 WEBKIT_DISABLE_COMPOSITING_MODE=1
fi
if ls /dev/dri/card* >/dev/null 2>&1; then
  export XDG_SESSION_TYPE=wayland GDK_BACKEND=wayland; RUN='cage -- /opt/qtars/window.py'
else
  export GDK_BACKEND=x11 XCURSOR_THEME=DMZ-White XCURSOR_SIZE=24; RUN='xinit /opt/qtars/window.py -- /usr/lib/xorg/Xorg :0 vt1 -keeptty -novtswitch -nolisten tcp -s 0 -logfile /run/qtars-user/xorg.log'
fi
exec dbus-run-session -- sh -c "pipewire & sleep 0.3; wireplumber & exec $RUN"
