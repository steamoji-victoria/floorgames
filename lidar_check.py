#!/usr/bin/env python3
"""
LiDAR remote diagnostic - runs unattended and saves a report you can send.
(Close RoboStudio and the LiDAR bridge first.)

    py lidar_check.py              (finds the port by itself, ~1-2 minutes)
    py lidar_check.py COM4
    py lidar_check.py --quick      (one short scan test instead of three)
    py lidar_check.py --fix-usb-power   (turns off Windows USB power saving first, then tests)

What it checks, without anyone touching the hardware:
  - the computer: Windows version, on charger or battery, power plan,
    USB power-saving setting, CP210x driver version, which USB port/hub the LiDAR is on
  - the LiDAR: model, health (resets it if it has shut itself down)
  - 3 scan tests of 10 s each: points per second AND motor speed (rotations per second)
    every second, so we can see whether the motor slows / wobbles before a failure
  - if USB drops: how long Windows takes to see the LiDAR again, then carries on
  - a verdict, plus a report file  lidar_report_<date>_<time>.txt  next to this script
"""
import ctypes
import datetime
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

BAUD = 460800
NOMINAL_HZ = 10.0              # C1 spins at about 10 rotations per second
QUICK = "--quick" in sys.argv
FIX_USB_POWER = "--fix-usb-power" in sys.argv
TRIALS = 1 if QUICK else 3
TRIAL_SECONDS = 5 if QUICK else 10
HERE = Path(__file__).resolve().parent
lines = []


def log(msg=""):
    print(msg, flush=True)
    lines.append(msg)


def section(title):
    log("")
    log(f"== {title} ==")


def run(cmd, timeout=25):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)
        return (out.stdout or "") + (out.stderr or "")
    except Exception as e:                              # noqa: BLE001 - report anything
        return f"(couldn't run: {e})"


# ------------------------------------------------------------------ computer
def fix_usb_power():
    """Turn off USB selective suspend and switch to the High performance plan (no admin needed)."""
    section("Fixing USB power settings")
    sub, setting = "2a737441-1930-4402-8d77-b2bebba308a3", "48e6b7a6-50f5-4782-a5d4-53bb8f07e226"
    for flag in ("/setacvalueindex", "/setdcvalueindex"):
        log(f"powercfg {flag} ... 0 -> {run(['powercfg', flag, 'SCHEME_CURRENT', sub, setting, '0']).strip() or 'ok'}")
    log(f"powercfg /setactive SCHEME_CURRENT -> {run(['powercfg', '/setactive', 'SCHEME_CURRENT']).strip() or 'ok'}")


def computer_info():
    if FIX_USB_POWER and sys.platform == "win32":
        fix_usb_power()
    section("Computer")
    log(f"Windows: {platform.platform()}")
    log(f"Python {platform.python_version()}, pyserial {serial.__version__}")
    if sys.platform != "win32":
        return

    class PowerStatus(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    ps = PowerStatus()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
        ac = {0: "ON BATTERY", 1: "on charger"}.get(ps.ACLineStatus, "unknown")
        pct = ps.BatteryLifePercent if ps.BatteryLifePercent != -1 else "?"
        log(f"Power: {ac}, battery {pct}%")

    scheme = run(["powercfg", "/getactivescheme"]).strip()
    log(f"Power plan: {scheme.split(':', 1)[-1].strip() if scheme else '?'}")
    usb = run(["powercfg", "/query", "SCHEME_CURRENT", "2a737441-1930-4402-8d77-b2bebba308a3",
               "48e6b7a6-50f5-4782-a5d4-53bb8f07e226"])
    idx = [ln.split(":")[-1].strip() for ln in usb.splitlines() if "Current" in ln and "Index" in ln]
    if len(idx) == 2:
        names = {"0x00000000": "off", "0x00000001": "ON"}
        log(f"USB selective suspend (power saving): on charger {names.get(idx[0], idx[0])}, "
            f"on battery {names.get(idx[1], idx[1])}")
    drv = run(["powershell", "-NoProfile", "-Command",
               "Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName -like '*CP210*' } | "
               "ForEach-Object { $_.DeviceName + ' | driver ' + $_.DriverVersion + ' | ' + $_.DriverProviderName }"])
    for ln in drv.strip().splitlines():
        if ln.strip():
            log(f"Driver: {ln.strip()}")

    section("USB path and controller health")
    ps = (
        "$d = Get-PnpDevice -PresentOnly | Where-Object { $_.FriendlyName -like '*CP210*' } | Select-Object -First 1; "
        "if ($d) { $id = $d.InstanceId; 'LiDAR adapter: ' + $d.Status + ' | ' + $d.FriendlyName; "
        "for ($i = 0; $i -lt 6 -and $id; $i++) { "
        "$p = (Get-PnpDeviceProperty -InstanceId $id -KeyName DEVPKEY_Device_Parent -ErrorAction SilentlyContinue).Data; "
        "if (-not $p) { break }; $pd = Get-PnpDevice -InstanceId $p -ErrorAction SilentlyContinue; "
        "'  plugged into: ' + $pd.Status + ' | ' + $pd.FriendlyName; $id = $p } }; "
        "Get-PnpDevice -PresentOnly -Class USB | Where-Object { $_.Status -ne 'OK' } | ForEach-Object { "
        "$code = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_ProblemCode "
        "-ErrorAction SilentlyContinue).Data; 'PROBLEM: ' + $_.Status + ' | ' + $_.FriendlyName + ' | code ' + $code }"
    )
    out = run(["powershell", "-NoProfile", "-Command", ps], timeout=40).strip()
    for ln in out.splitlines():
        if ln.strip():
            log(ln.rstrip())
    if "PROBLEM:" not in out:
        log("No USB controllers or hubs flagged with a problem.")


# ------------------------------------------------------------------ port
def find_lidar():
    for p in list_ports.comports():
        if p.vid == 0x10C4 or "CP210" in (p.description or ""):
            return p
    return None


def wait_for_lidar(seconds=25):
    t0 = time.time()
    while time.time() - t0 < seconds:
        p = find_lidar()
        if p:
            return p, time.time() - t0
        time.sleep(0.5)
    return None, None


def open_port(dev):
    ser = serial.Serial(dev, BAUD, timeout=1, write_timeout=2, rtscts=False, dsrdtr=False, xonxoff=False)
    ser.dtr = False
    time.sleep(0.5)
    ser.reset_input_buffer()
    return ser


def close_quietly(ser):
    for action in (lambda: ser.write(b"\xA5\x25"), ser.close):
        try:
            action()
        except Exception:                               # noqa: BLE001
            pass


def ask(ser, cmd, size):
    ser.reset_input_buffer()
    ser.write(bytes([0xA5, cmd]))
    reply = ser.read(7 + size)
    return reply[7:] if len(reply) >= 7 + size else None


def health(ser):
    h = ask(ser, 0x52, 3)
    if not h:
        log("Health: no answer")
        return None
    status = {0: "Good", 1: "Warning", 2: "ERROR"}.get(h[0], f"unknown ({h[0]})")
    code = h[1] | h[2] << 8
    log(f"Health: {status} (error code {code})")
    return h[0], code


# ------------------------------------------------------------------ scan test
def motor_cmd(rpm):
    """MOTOR_SPEED_CTRL (0xA8) packet: what Slamtec's SDK sends to set the built-in motor's speed."""
    pkt = bytes([0xA5, 0xA8, 0x02, rpm & 0xFF, rpm >> 8])
    cs = 0
    for b in pkt:
        cs ^= b
    return pkt + bytes([cs])


def scan_trial(ser, seconds, motor=True):
    """Scan for `seconds`; per second, count points and full rotations. Stops early on a USB drop."""
    ser.write(b"\xA5\x25")
    time.sleep(0.1)
    if motor:
        log("    Sending 'motor speed 600 rpm' first (as Slamtec's SDK does), waiting 1.5 s to spin up...")
        ser.write(motor_cmd(600))
        time.sleep(1.5)
    else:
        pass
    ser.reset_input_buffer()
    ser.write(b"\xA5\x20")
    old = ser.timeout
    ser.timeout = 3
    desc = ser.read(7)
    ser.timeout = old
    res = {"started": len(desc) == 7 and desc[:2] == b"\xA5\x5A", "points": [], "revs": [],
           "dropped": None, "rev_times": [], "raw": 0, "first_data": None}
    if not res["started"]:
        return res
    t0 = time.time()
    buf = bytearray()
    pts = revs = 0
    sec = 1
    try:
        while True:
            now = time.time() - t0
            if now >= sec:
                res["points"].append(pts)
                res["revs"].append(revs)
                log(f"    {sec:2d} s: {pts:5d} points, {revs:2d} rotations")
                pts = revs = 0
                sec += 1
                if sec > seconds:
                    break
            chunk = ser.read(ser.in_waiting or 1)
            if chunk and res["first_data"] is None:
                res["first_data"] = time.time() - t0
            res["raw"] += len(chunk)
            buf += chunk
            while len(buf) >= 5:
                s, inv, chk = buf[0] & 1, (buf[0] >> 1) & 1, buf[1] & 1
                if s == inv or not chk:
                    del buf[0]
                    continue
                if s:
                    revs += 1
                    res["rev_times"].append(time.time() - t0)
                pts += 1
                del buf[:5]
    except (serial.SerialException, OSError) as e:
        res["dropped"] = (time.time() - t0, str(e).splitlines()[0])
        res["points"].append(pts)
        res["revs"].append(revs)
        log(f"    USB DROPPED at {res['dropped'][0]:.1f} s ({pts} points in that last part-second)")
    fd = f"{res['first_data']:.1f} s" if res["first_data"] is not None else "never"
    log(f"    Raw bytes received: {res['raw']}, first data after: {fd}")
    try:
        ser.write(b"\xA5\x25")
    except Exception:                                   # noqa: BLE001
        pass
    return res


def summarize(res):
    full = res["revs"][:-1] if res["dropped"] else res["revs"]
    rt = res["rev_times"]
    periods = [b - a for a, b in zip(rt, rt[1:])]
    if not periods:
        log("  Result: NO scan data arrived, so motor speed couldn't be measured.")
        return None, 0.0, 0
    hz = 1 / statistics.mean(periods)
    wobble = (statistics.pstdev(periods) / statistics.mean(periods) * 100) if len(periods) > 2 else 0.0
    pts = statistics.mean(res["points"][:len(full)]) if full else 0
    log(f"  Result: motor {hz:.1f} rotations/s (normal ~{NOMINAL_HZ:.0f}), speed wobble {wobble:.1f}%, "
        f"{pts:.0f} points/s")
    return hz, wobble, pts


# ------------------------------------------------------------------ main
def main():
    stamp = datetime.datetime.now()
    log(f"LiDAR diagnostic report - {stamp:%Y-%m-%d %H:%M:%S}")
    computer_info()

    section("USB")
    for p in list_ports.comports():
        log(f"{p.device}: {p.description} | {p.hwid}")
    port = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else None
    if not port:
        p = find_lidar()
        if not p:
            log("LiDAR not visible yet - waiting up to 25 s for Windows to find it...")
            p, waited = wait_for_lidar()
        if not p:
            return verdict(["Windows can't see the LiDAR at all. Someone needs to unplug it for 10 s and "
                            "plug it back in (ideally into a powered USB hub)."])
        port = p.device

    section("LiDAR")
    try:
        ser = open_port(port)
    except serial.SerialException as e:
        return verdict([f"Can't open {port}: {e}. Is RoboStudio or the bridge still running?"])
    info = ask(ser, 0x50, 20)
    if info:
        log(f"Model {info[0]}, firmware {info[2]}.{info[1]:02d}, hardware {info[3]}, serial {info[4:].hex().upper()}")
    else:
        log("No answer to 'device info'.")
    h = health(ser)
    if h and h[0] == 2:
        log("LiDAR had shut itself down (protection stop). Sending RESET...")
        ser.write(b"\xA5\x40")
        time.sleep(2)
        ser.reset_input_buffer()
        h = health(ser)

    results, findings = [], []
    for trial in range(1, TRIALS + 1):
        section(f"Scan test {trial} of {TRIALS} ({TRIAL_SECONDS} s)")
        try:
            res = scan_trial(ser, TRIAL_SECONDS, motor=False)
        except (serial.SerialException, OSError) as e:
            res = {"started": False, "dropped": (0, str(e).splitlines()[0]), "points": [], "revs": [],
                   "rev_times": []}
        if not res["started"] and not res["dropped"]:
            log("  The LiDAR didn't start scanning (no reply to the scan command).")
            results.append(("nostart", 0, 0, 0))
        else:
            hz, wobble, pts = summarize(res)
            results.append(("drop" if res["dropped"] else "ok", hz, wobble, pts))
        if res["dropped"]:
            close_quietly(ser)
            log("  Waiting for Windows to see the LiDAR again...")
            p, waited = wait_for_lidar()
            if not p:
                findings.append("After the drop, the LiDAR did not come back on USB within 25 s.")
                break
            log(f"  Back as {p.device} after {waited:.1f} s.")
            time.sleep(1)
            try:
                ser = open_port(p.device)
                ser.write(b"\xA5\x25")          # the LiDAR may still be scanning: stop it, clear the leftovers
                time.sleep(0.5)
                ser.reset_input_buffer()
            except serial.SerialException as e:
                findings.append(f"Couldn't reopen after the drop: {e}")
                break
        h = health(ser)
        if h and h[0] == 2:
            findings.append(f"Health went to ERROR (code {h[1]}) after scan test {trial}.")
            ser.write(b"\xA5\x40")
            time.sleep(2)
            ser.reset_input_buffer()
        time.sleep(2)
    close_quietly(ser)

    # ---- verdict
    oks = [r for r in results if r[0] == "ok"]
    drops = [r for r in results if r[0] == "drop"]
    nodata = [r for r in results if r[0] != "nostart" and r[1] is None]
    slow = [r for r in results if r[0] != "nostart" and r[1] and r[1] < NOMINAL_HZ * 0.85]
    wobbly = [r for r in results if r[0] != "nostart" and r[1] and r[2] > 5]
    if results and len(oks) == len(results) and not slow and not wobbly:
        findings.insert(0, "LiDAR is HEALTHY on this computer and port: every scan test ran fully at normal "
                           "speed. If the bridge still fails, it's a software problem - send this report.")
    if drops:
        findings.insert(0, f"USB dropped in {len(drops)} of {len(results)} scan tests.")
        findings.append("Slamtec's FAQ: health error code 4 = insufficient supply voltage. Fix: connect the LiDAR "
                        "through a powered USB hub (its own wall adapter, 5V 2A or more) and keep the "
                        "USB cable under 1 m.")
        if nodata:
            findings.append("The LiDAR accepted the scan command, but the USB adapter reset BEFORE any scan data "
                            "arrived - i.e. while the motor and laser were starting up. That's the classic sign of "
                            "the start-up current pulling the USB port's power down.")
        elif not slow and not wobbly:
            findings.append("The motor speed was normal right up to each drop, so the LiDAR itself seems fine: "
                            "this points to USB power or the USB connection (port, cable, hub).")
    if slow:
        findings.append("The motor ran SLOW (well under 10 rotations/s). The LiDAR protects itself when its "
                        "scan speed is too slow: a power supply sagging under load, or a motor fault.")
    if wobbly:
        findings.append("The motor speed WOBBLED (over 5% variation). The LiDAR protects itself when its "
                        "scan speed is unstable: power sagging, or a motor/bearing fault.")
    if len(results) == 3:
        with_motor = [results[0][0], results[2][0]]
        if all(x == "ok" for x in with_motor) and results[1][0] != "ok":
            findings.insert(0, "FIXED BY THE MOTOR COMMAND: tests 1 and 3 (motor speed sent first) worked, "
                               "test 2 (no motor command) failed. The updated lidar_bridge.py now sends it.")
    if any(r[0] == "nostart" for r in results):
        findings.append("In some tests the LiDAR refused to start scanning even though it answered other commands.")
    return verdict(findings or ["No clear pattern - send this report."], stamp)


def verdict(findings, stamp=None):
    section("Verdict")
    for f in findings:
        log(f"- {f}")
    stamp = stamp or datetime.datetime.now()
    out = HERE / f"lidar_report_{stamp:%Y-%m-%d_%H%M}.txt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nReport saved: {out}")


if __name__ == "__main__":
    main()
