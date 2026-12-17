#!/usr/bin/env python3
"""
LiDAR bridge for the floor game.

Reads the Slamtec RPLIDAR C1, finds feet on the floor, converts them to
positions on the projected image, and sends them to the game over UDP.

Install (once):   py -m pip install pyserial numpy
Close RoboStudio first - only one program can use the COM port.

Setup (run from this folder, with the projector on):
  1. Clear the play area, then record what the empty room looks like:
       py lidar_bridge.py background 
  2. Start the game and press C to show the 4 numbered targets:
       py bubble_game.py
     Then, in a second window:
       py lidar_bridge.py calibrate 
     Put a small object (a mug, a shoe) on each target when asked.
  3. Run it (leave it running while the game runs):
       py lidar_bridge.py run 

Redo step 1 if furniture moves, and step 2 if the projector or LiDAR moves.
"""

import argparse
import json
import math
import socket
import sys
import time
from pathlib import Path

import numpy as np
import serial
from serial.tools import list_ports

BAUD = 460800                      # RPLIDAR C1 speed
HERE = Path(__file__).resolve().parent
BG_FILE = HERE / "background.json"
CAL_FILE = HERE / "calibration.json"
UDP_ADDR = ("127.0.0.1", 5005)

BINS = 720                         # background resolution: 0.5 degree per bin
BG_MARGIN_M = 0.10                 # a point must be 10 cm closer than the empty room to count
MAX_RANGE_M = 8.0                  # ignore anything further away
MIN_POINTS = 2                     # points needed to count as a foot
EDGE_MARGIN = 0.05                 # keep feet slightly outside the image edge too
STANDING_IGNORE_M = 0.35           # during calibration, ignore anything this close to where you stand

# Calibration targets, as fractions of the image (must match bubble_game.py).
TARGETS = [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)]
TARGET_NAMES = ["1 (top-left)", "2 (top-right)", "3 (bottom-right)", "4 (bottom-left)"]


# ---------------------------------------------------------------- LiDAR driver
class LidarError(Exception):
    pass


def find_port(port):
    """'auto' -> the Silicon Labs CP210x port the RPLIDAR uses (or the only port there is)."""
    if port.lower() != "auto":
        return port
    ports = list(list_ports.comports())
    lidar = [p for p in ports if p.vid == 0x10C4 or "CP210" in (p.description or "")]
    if len(lidar) == 1:
        print(f"LiDAR found on {lidar[0].device} ({lidar[0].description})")
        return lidar[0].device
    if not lidar and len(ports) == 1:
        print(f"Using the only COM port: {ports[0].device} ({ports[0].description})")
        return ports[0].device
    if not ports:
        raise LidarError("LiDAR has disappeared from USB (Windows sees no COM ports at all)")
    listing = "\n".join(f"  {p.device}: {p.description}" for p in ports)
    raise LidarError("Couldn't pick the LiDAR's COM port automatically. Ports found:\n" + listing +
             "\nPlug the LiDAR in (CP210x driver installed?), or use --port COMx.")



class RPLidar:
    """Minimal driver for the RPLIDAR standard scan protocol."""

    def __init__(self, port):
        try:
            self.ser = serial.Serial(port, BAUD, timeout=1, write_timeout=2,
                                     rtscts=False, dsrdtr=False, xonxoff=False)
        except serial.SerialException as e:
            raise LidarError(f"Can't open {port}: {e}\nIs RoboStudio still open, or is it a different COM port?")
        self.ser.dtr = False       # adapters that switch the motor with DTR: low = on
        time.sleep(0.5)            # give the LiDAR a moment after the port opens / it powers up
        self.ser.reset_input_buffer()

    def _stop(self):
        self.ser.write(b"\xA5\x25")
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def _motor(self, rpm=600):
        """MOTOR_SPEED_CTRL (0xA8): tell the built-in motor to spin, as Slamtec's SDK does before a scan.
        (A C1 left at speed 0 never sends scan data and shuts itself down after a few seconds.)"""
        pkt = bytes([0xA5, 0xA8, 0x02, rpm & 0xFF, rpm >> 8])
        cs = 0
        for b in pkt:
            cs ^= b
        self.ser.write(pkt + bytes([cs]))

    def _start(self):
        """Start a scan. The C1 can be slow to answer while its motor spins up, so wait,
        and if it still doesn't answer, reset it and try again (3 tries)."""
        for attempt in range(3):
            self._stop()
            self.ser.write(b"\xA5\x20")
            old_timeout, self.ser.timeout = self.ser.timeout, 3
            desc = self.ser.read(7)
            self.ser.timeout = old_timeout
            if len(desc) == 7 and desc[0] == 0xA5 and desc[1] == 0x5A:
                return
            self.ser.write(b"\xA5\x40")      # RESET, then give it time to reboot
            time.sleep(2)
            self.ser.reset_input_buffer()
        raise RuntimeError("No scan response from the LiDAR (tried 3 times, with resets)")

    def revolutions(self):
        """Yield one full turn at a time: a list of (angle_degrees, distance_m)."""
        self._start()
        scan, buf = [], bytearray()
        starts = 0                         # ignore everything before the 2nd turn begins
        try:
            while True:
                buf += self.ser.read(self.ser.in_waiting or 5)
                while len(buf) >= 5:
                    start_flag = buf[0] & 1
                    inverse_flag = (buf[0] >> 1) & 1
                    check_bit = buf[1] & 1
                    if start_flag == inverse_flag or not check_bit:
                        del buf[0]         # out of step: slide along one byte
                        continue
                    angle = ((buf[1] >> 1) | (buf[2] << 7)) / 64.0
                    dist = (buf[3] | (buf[4] << 8)) / 4000.0
                    del buf[:5]
                    if start_flag:
                        starts += 1
                        if starts > 2 and scan:
                            yield scan
                        scan = []
                    if starts >= 2 and dist > 0 and angle < 360:
                        scan.append((angle, dist))
        finally:
            try:
                self._stop()
            except (serial.SerialException, OSError):
                pass               # don't let a failed "stop" hide the real error

    def collect(self, turns, skip=3):
        """Grab a fixed number of full turns, then stop."""
        out = []
        for i, scan in enumerate(self.revolutions()):
            if i >= skip:
                out.append(scan)
            if len(out) >= turns:
                break
        return out

    def close(self):
        try:
            self._stop()
        except (serial.SerialException, OSError):
            pass                                   # already unplugged / reset - nothing to stop
        try:
            self.ser.close()
        except (serial.SerialException, OSError):
            pass


# ---------------------------------------------------------------- processing
def to_bin(angle):
    return int(angle * BINS / 360.0) % BINS


def load_background():
    if not BG_FILE.exists():
        sys.exit("No background yet. Run:  py lidar_bridge.py background ")
    raw = json.loads(BG_FILE.read_text())
    bg = np.array([math.inf if v is None else v for v in raw])
    # Widen each object by one bin so its edges don't flicker as "feet".
    return np.minimum(np.minimum(bg, np.roll(bg, 1)), np.roll(bg, -1))


def foreground(scan, bg):
    """Points that are clearly closer than the empty room, sorted by angle."""
    pts = [(a, d) for a, d in scan
           if d <= MAX_RANGE_M and d < bg[to_bin(a)] - BG_MARGIN_M]
    pts.sort()
    return pts


def clusters(pts):
    """Group neighbouring points into blobs; return [(x, y, n_points)]."""
    xy = [(d * math.cos(math.radians(a)), d * math.sin(math.radians(a)), d) for a, d in pts]
    groups, cur = [], []
    for p in xy:
        gap = 0.05 + 0.02 * p[2]   # allow wider gaps further away (points spread out)
        if cur and math.dist(p[:2], cur[-1][:2]) > gap:
            groups.append(cur)
            cur = []
        cur.append(p)
    if cur:
        groups.append(cur)
    # A blob that straddles 0 degrees is split at the ends of the list: rejoin it.
    if len(groups) > 1 and math.dist(groups[0][0][:2], groups[-1][-1][:2]) <= 0.1:
        groups[0] = groups.pop() + groups[0]
    return [(sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g), len(g))
            for g in groups if len(g) >= MIN_POINTS]


def fit_homography(src, dst):
    """Perspective map from 4 floor points (metres) to 4 image points (0-1)."""
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    h = np.linalg.solve(np.array(a, float), np.array(b, float))
    return np.append(h, 1.0).reshape(3, 3)


def to_image(H, x, y):
    w = H[2, 0] * x + H[2, 1] * y + H[2, 2]
    return ((H[0, 0] * x + H[0, 1] * y + H[0, 2]) / w,
            (H[1, 0] * x + H[1, 1] * y + H[1, 2]) / w)


# ---------------------------------------------------------------- commands
def cmd_background(lidar):
    input("Clear the play area (people and objects out), then press Enter...")
    print("Recording the empty room for ~3 seconds...")
    bg = np.full(BINS, math.inf)
    for scan in lidar.collect(30):
        for a, d in scan:
            b = to_bin(a)
            bg[b] = min(bg[b], d)
    BG_FILE.write_text(json.dumps([None if math.isinf(v) else round(float(v), 4) for v in bg]))
    print(f"Saved {BG_FILE.name}: {int(np.isfinite(bg).sum())} of {BINS} directions have something in them.")


CAL_TURNS = 20             # scans per target
CAL_KEEP_M = 0.05          # per-scan readings must agree within 5 cm of the median
CAL_MIN_GOOD = 8           # ...and at least this many must agree
MIN_TARGET_GAP_M = 0.25    # two targets can't be closer than this


def measure_object(lidar, bg, near_me):
    """Median position of the object over CAL_TURNS scans, or None if unsteady/missing."""
    found = []
    for scan in lidar.collect(CAL_TURNS):
        blobs = [c for c in clusters(foreground(scan, bg)) if not near_me(c)]
        if blobs:
            found.append(max(blobs, key=lambda c: c[2])[:2])
    if len(found) < CAL_MIN_GOOD:
        print(f"  Only saw something in {len(found)} of {CAL_TURNS} scans.")
        return None
    arr = np.array(found)
    med = np.median(arr, axis=0)
    good = arr[np.linalg.norm(arr - med, axis=1) <= CAL_KEEP_M]
    if len(good) < CAL_MIN_GOOD:
        print(f"  Readings jumped around ({len(good)} of {len(found)} agreed) - "
              "is something else moving in the play area?")
        return None
    spread_cm = float(np.linalg.norm(good - good.mean(axis=0), axis=1).max()) * 100
    x, y = good.mean(axis=0)
    print(f"  Got it: {math.hypot(x, y):.2f} m from the LiDAR "
          f"({len(good)}/{CAL_TURNS} scans agree, within {spread_cm:.1f} cm).")
    return float(x), float(y)


def is_convex_in_order(pts):
    signs = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        signs.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx) > 0)
    return all(signs) or not any(signs)


def cmd_calibrate(lidar):
    bg = load_background()
    print("Make sure the game is showing its 4 numbered targets (press C in the game).")
    print("\nThe LiDAR sees the whole room, including you. Pick a spot outside the play area")
    print("(mark it with tape) and stand there every time you press Enter.")
    input("Stand on your spot, then press Enter...")
    standing = []
    for scan in lidar.collect(10):
        standing += [c[:2] for c in clusters(foreground(scan, bg))]
    print(f"  Noted where you're standing ({len(set((round(x, 1), round(y, 1)) for x, y in standing))} spots to ignore).")

    def near_me(c):
        return any(math.dist(c[:2], s) < STANDING_IGNORE_M for s in standing)

    while True:
        floor_pts = []
        for name in TARGET_NAMES:
            while True:
                input(f"\nPut the object on target {name}, go back to your spot, press Enter...")
                p = measure_object(lidar, bg, near_me)
                if p is None:
                    print("  Try again: object tall enough to cross the scan line? You back on your spot?")
                    continue
                close = [i + 1 for i, q in enumerate(floor_pts) if math.dist(p, q) < MIN_TARGET_GAP_M]
                if close:
                    print(f"  That's the same place as target {close[0]} - is the object on target {name}? Try again.")
                    continue
                floor_pts.append(p)
                break
            input("  Remove the object, go back to your spot, then press Enter...")

        if not is_convex_in_order(floor_pts):
            print("\n!! The 4 points don't make a clean 4-sided shape in order 1-2-3-4.")
            print("   Probably a target was measured out of order. Let's redo all 4.")
            continue
        break

    H = fit_homography(floor_pts, TARGETS)
    top = math.dist(floor_pts[0], floor_pts[1]) / 0.8      # targets sit at 10%..90%
    side = math.dist(floor_pts[1], floor_pts[2]) / 0.8
    print(f"\nProjected picture on the floor is about {top:.2f} m x {side:.2f} m.")

    # Optional accuracy check in the middle of the picture
    ans = input("\nOptional check: put the object in the MIDDLE of the picture, go back to your spot,\n"
                "and press Enter (or type s + Enter to skip)... ").strip().lower()
    if ans != "s":
        p = measure_object(lidar, bg, near_me)
        if p:
            u, v = to_image(H, *p)
            err = math.hypot(u - 0.5, v - 0.5) * 100
            print(f"  Middle measured at ({u:.2f}, {v:.2f}) - off by {err:.0f}% of the picture "
                  f"(~{err / 100 * top * 100:.0f} cm).")
            print("  " + ("Good." if err <= 5 else "That's a lot - check the targets and redo calibration."))

    CAL_FILE.write_text(json.dumps({"H": H.tolist(), "floor_points": floor_pts}))
    print(f"\nSaved {CAL_FILE.name}. You're ready to play.")


RECONNECT_WAIT_S = 2


def cmd_run(port, verbose):
    """Send feet to the game. If the LiDAR drops off USB, keep retrying until it's back."""
    bg = load_background()
    if not CAL_FILE.exists():
        sys.exit("No calibration yet. Run:  py lidar_bridge.py calibrate")
    H = np.array(json.loads(CAL_FILE.read_text())["H"])
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print(f"Sending feet to the game on UDP {UDP_ADDR[1]}. Ctrl+C to stop.")
    drops = 0
    last_error, last_error_at = "", 0.0
    total_scans = 0
    while True:
        lidar = None
        try:
            lidar = RPLidar(find_port(port))
            turns, last_report, announced, total_scans = 0, time.time(), False, 0
            for scan in lidar.revolutions():
                total_scans += 1
                if drops and not announced:                     # first scan after a reconnect
                    print(f"Reconnected - scanning again (USB drops so far: {drops}).")
                    announced, last_error = True, ""
                feet = []
                for x, y, _ in clusters(foreground(scan, bg)):
                    u, v = to_image(H, x, y)
                    if -EDGE_MARGIN <= u <= 1 + EDGE_MARGIN and -EDGE_MARGIN <= v <= 1 + EDGE_MARGIN:
                        feet.append([round(u, 4), round(v, 4)])
                sock.sendto(json.dumps({"feet": feet}).encode(), UDP_ADDR)
                turns += 1
                if time.time() - last_report >= 2:
                    rate = turns / (time.time() - last_report)
                    msg = f"{rate:4.1f} scans/s"
                    if verbose:
                        msg += f", {len(feet)} feet: {feet}"
                    print(msg)
                    turns, last_report = 0, time.time()
        except (serial.SerialException, OSError, RuntimeError, LidarError) as e:
            drops += 1
            first_line = str(e).splitlines()[0] if str(e) else type(e).__name__
            first_line = f"{type(e).__name__}: {first_line}, after {total_scans} scans"
            if first_line != last_error or time.time() - last_error_at > 30:
                print(f"LiDAR connection lost ({first_line}). Retrying every {RECONNECT_WAIT_S} s...")
                if "disappeared" in first_line:
                    print("  -> Unplug the LiDAR's USB cable and plug it back in. If this keeps happening,")
                    print("     the USB port can't power the LiDAR's motor: use a powered USB hub.")
                last_error, last_error_at = first_line, time.time()
            sock.sendto(json.dumps({"feet": []}).encode(), UDP_ADDR)    # clear feet in the game
        finally:
            if lidar:
                lidar.close()
        time.sleep(RECONNECT_WAIT_S)


def main():
    p = argparse.ArgumentParser(description="RPLIDAR C1 -> floor game bridge")
    p.add_argument("command", choices=["background", "calibrate", "run"])
    p.add_argument("--port", default="auto", help="COM port, e.g. COM4 (default: find the LiDAR automatically)")
    p.add_argument("--verbose", action="store_true", help="print foot positions while running")
    args = p.parse_args()

    if args.command == "run":
        try:
            cmd_run(args.port, args.verbose)
        except KeyboardInterrupt:
            print("\nStopped.")
        return

    try:
        lidar = RPLidar(find_port(args.port))
    except LidarError as e:
        sys.exit(str(e))
    try:
        if args.command == "background":
            cmd_background(lidar)
        else:
            cmd_calibrate(lidar)
    except KeyboardInterrupt:
        print("\nStopped.")
    except (serial.SerialException, OSError) as e:
        sys.exit(f"\nLost the LiDAR during {args.command} ({e}).\n"
                 "Check the USB cable / power, then run it again.")
    finally:
        lidar.close()


if __name__ == "__main__":
    main()
