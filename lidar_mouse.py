#!/usr/bin/env python3
"""
LiDAR -> mouse, so Scratch (or any program) can be played with feet.

The pointer follows a foot on the floor. By default it only MOVES the pointer
(no clicks), so in Scratch use:  mouse x / mouse y, touching mouse-pointer?
Add --click to also make a new foot landing (a stomp) click, for
"when this sprite clicked" / "mouse down?".

Windows only. No extra installs.

Use:
  1. Calibrate as usual with bubble_game.py on the projector (press C for targets).
  2. Close the game. Open Scratch on the projector and make the project full screen.
  3. Run, in two windows:
       py lidar_bridge.py run
       py lidar_mouse.py
     (py lidar_mouse.py --list   shows the screens; add --display N to choose one)

The mouse is only taken over while someone is on the floor. To stop: step off
the floor, click this window, press Ctrl+C.
"""

import argparse
import ctypes
import json
import math
import socket
import sys
import time

UDP_PORT = 5005
FRAME_S = 1 / 60          # pointer update rate
SMOOTHING = 0.5           # 0-1: how far the pointer moves toward the foot each frame
FOOT_TIMEOUT_S = 0.5      # let go of the mouse when nobody has been seen for this long
NEW_FOOT_DIST = 0.08      # a foot further than this (fraction of the image) from recent feet is "new"
NEW_FOOT_MEMORY_S = 0.4   # ...and nothing was near that spot for this long
CLICK_HOLD_S = 0.08       # long enough for Scratch (30 frames/s) to notice "mouse down"


# ---------------------------------------------------------------- foot tracking
class Tracker:
    """Picks one foot to follow and spots new feet landing (clicks)."""

    def __init__(self):
        self.pointer = None            # followed foot, as image fractions (u, v)
        self.recent = []               # (time, u, v) of every foot seen lately
        self.last_seen = 0.0

    def update(self, feet, now):
        """feet: list of (u, v). Returns a list of positions to click at."""
        self.recent = [r for r in self.recent if now - r[0] <= NEW_FOOT_MEMORY_S]
        clicks = []
        for u, v in feet:
            if all(math.hypot(u - ru, v - rv) > NEW_FOOT_DIST for _, ru, rv in self.recent):
                clicks.append((u, v))
        if feet:
            self.last_seen = now
            if clicks:
                self.pointer = clicks[-1]                          # jump to the newest stomp
            elif self.pointer is None:
                self.pointer = feet[0]
            else:                                                  # keep following the same foot
                self.pointer = min(feet, key=lambda f: math.hypot(f[0] - self.pointer[0],
                                                                  f[1] - self.pointer[1]))
        self.recent += [(now, u, v) for u, v in feet]
        return clicks

    def active(self, now):
        return self.pointer is not None and now - self.last_seen <= FOOT_TIMEOUT_S


# ---------------------------------------------------------------- Windows mouse
class WindowsMouse:
    def __init__(self):
        if sys.platform != "win32":
            sys.exit("lidar_mouse.py controls the Windows mouse, so it needs to run on Windows.")
        from ctypes import wintypes
        self.user32 = ctypes.windll.user32
        try:                                   # use real pixels even with display scaling (125% etc.)
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            self.user32.SetProcessDPIAware()
        self.monitors = []
        proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.POINTER(wintypes.RECT), ctypes.c_double)

        def found(_mon, _dc, rect, _data):
            r = rect.contents
            self.monitors.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
            return 1
        self._cb = proc(found)
        self.user32.EnumDisplayMonitors(None, None, self._cb, 0)

    def move(self, x, y):
        self.user32.SetCursorPos(int(x), int(y))

    def down(self):
        self.user32.mouse_event(0x0002, 0, 0, 0, 0)

    def up(self):
        self.user32.mouse_event(0x0004, 0, 0, 0, 0)


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description="Turn LiDAR foot positions into mouse input")
    p.add_argument("--display", type=int, help="screen number from --list (default: the projector)")
    p.add_argument("--list", action="store_true", help="list screens and exit")
    p.add_argument("--click", action="store_true", help="also click when a new foot lands (default: move only)")
    args = p.parse_args()

    mouse = WindowsMouse()
    mons = mouse.monitors
    for i, (x, y, w, h) in enumerate(mons):
        tag = " (main screen)" if (x, y) == (0, 0) else ""
        print(f"Screen {i}: {w}x{h} at ({x}, {y}){tag}")
    if args.list:
        return

    if args.display is None:                   # default: the screen that isn't the main one
        others = [i for i, m in enumerate(mons) if m[:2] != (0, 0)]
        args.display = others[0] if others else 0
    if not 0 <= args.display < len(mons):
        sys.exit(f"No screen {args.display}. Use --list to see them.")
    sx, sy, sw, sh = mons[args.display]
    print(f"Driving the mouse on screen {args.display} ({'move + click' if args.click else 'move only, no clicks'}). "
          "Step off the floor and press Ctrl+C here to stop.")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("127.0.0.1", UDP_PORT))
    except OSError:
        sys.exit("Port 5005 is busy. Close bubble_game.py first (only one program can listen).")
    sock.setblocking(False)

    tracker = Tracker()
    cx = cy = None                             # smoothed pointer position, in pixels
    release_at = None
    try:
        while True:
            now = time.time()
            while True:                        # newest foot positions from the bridge
                try:
                    data, _ = sock.recvfrom(65536)
                except BlockingIOError:
                    break
                feet = [tuple(f) for f in json.loads(data)["feet"]]
                for u, v in tracker.update(feet, now):
                    if not args.click:
                        continue
                    cx, cy = sx + u * sw, sy + v * sh        # snap to the stomp, then click
                    mouse.move(cx, cy)
                    if release_at is None:
                        mouse.down()
                    release_at = now + CLICK_HOLD_S

            if tracker.active(now):
                tx, ty = sx + tracker.pointer[0] * sw, sy + tracker.pointer[1] * sh
                if cx is None:
                    cx, cy = tx, ty
                cx += (tx - cx) * SMOOTHING
                cy += (ty - cy) * SMOOTHING
                mouse.move(cx, cy)
            else:
                cx = cy = None                 # nobody on the floor: hands off the mouse

            if release_at is not None and now >= release_at:
                mouse.up()
                release_at = None
            time.sleep(FRAME_S)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if release_at is not None:
            mouse.up()


if __name__ == "__main__":
    main()
