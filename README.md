# Steamoji Victoria floor games

Interactive projected floor games for kids. A Slamtec RPLIDAR C1 lying on the floor spots feet, a Windows laptop turns them into game input, and a projector paints the game onto the floor.

![Floor games](docs/images/floor_games_preview.png)

```
RPLIDAR C1 --USB--> laptop: lidar_bridge.py --UDP 5005--> game (or lidar_mouse.py) --HDMI--> projector --> floor
```

## What's here

| Path | What it is |
| --- | --- |
| `Floor Games.bat` | Menu: pick a game, the Scratch mouse, or calibrate |
| `lidar_bridge.py` | Reads the LiDAR, finds feet, maps them onto the picture, sends them to the games |
| `lidar_check.py` | Unattended LiDAR diagnostic; writes a report file |
| `lidar_mouse.py` | Feet drive the Windows mouse pointer (for Scratch projects) |
| `floor_common.py` | Shared game code: display, foot tracking, keys, logos |
| `bubble_game.py` | Stomp the Steamoji bubbles |
| `bubble_blitz.py` | 15-second bubble challenge with a score |
| `football_game.py` | Kick two balls into the nets |
| `footprints.py` | Coloured footprints that follow each person and fade |
| `brick_breaker.py` | Breakout, with the paddle moved by feet |
| `lidar_clamp/` | 3D-printable hold-down clamp for the C1 (STL + preview) |
| `SETUP.txt` | Short setup notes |

## Hardware

- Slamtec RPLIDAR C1 with its USB adapter board (460800 baud, CP210x USB-serial)
- Windows 10/11 laptop
- Projector, mounted high and angled down at the floor (Front/Ceiling projection mode)
- A powered USB hub (own wall adapter, 5 V 2 A or more) between the laptop and the LiDAR is strongly recommended; see Troubleshooting

## Setup

1. Install Python 3.12 or newer from python.org (tick **Add python.exe to PATH**).
2. In this folder: `py -m pip install -r requirements.txt` (pyserial, numpy, pygame-ce).
3. Plug in the LiDAR; it should appear in Device Manager as **Silicon Labs CP210x USB to UART Bridge (COMx)**. If not, install the Silicon Labs CP210x driver.
4. Run `py lidar_check.py`: it should report the LiDAR's model and a healthy scan.
5. Connect the projector and press **Win+P → Extend**.
6. Double-click `Floor Games.bat`. The first time, it runs calibration.

## Calibration

Run it (menu **C**) the first time on a computer and whenever the projector, its zoom or keystone, or the LiDAR moves.

1. **Empty room:** clear the play area; the bridge records what the room looks like.
2. **Four targets:** stand on a spot just outside the play area, press Enter, then for each projected target put a narrow but tall object on it (5–10 cm wide and at least 45–60 cm tall, such as a tall water bottle) so it crosses the LiDAR's scan line, step back and press Enter.

Calibration rejects unsteady readings, a target measured twice, and targets out of order. It reports the picture's size on the floor, and offers an accuracy check in the middle of the picture. It writes `background.json` and `calibration.json` (not committed; they are specific to each installation).

## Playing

| Menu key | Game |
| --- | --- |
| 1 | Bubbles |
| 2 | Bubble Blitz |
| 3 | Football |
| 4 | Footprints |
| 5 | Brick breaker |
| 6 | Scratch mouse, move only |
| 7 | Scratch mouse, move + click |
| C | Calibrate |
| Q | Quit (stops the bridge) |

In a game: **Esc** menu, **R** reset, **D** show detected feet, **C** show calibration targets, **Space** starts a Bubble Blitz round. Dragging the laptop's mouse acts as a test foot, so games can be tried without the LiDAR.

## Command line

```
py lidar_check.py [COMx] [--quick] [--fix-usb-power]
py lidar_bridge.py background | calibrate | run  [--port COMx] [--verbose]
py bubble_game.py --display 1 [--windowed] [--targets]
py lidar_mouse.py [--list] [--display N] [--click]
```

`--port` defaults to `auto`, which finds the CP210x adapter. Settings for the menu (`SCREEN`, `PORT`) are at the top of `Floor Games.bat`.

## How the bridge talks to games

`lidar_bridge.py run` sends one UDP datagram per LiDAR rotation (about 10 per second) to `127.0.0.1:5005`:

```json
{"feet": [[0.42, 0.61], [0.55, 0.30]]}
```

Each foot is `[u, v]` in picture coordinates: 0..1 across and down the projected image. Any program that listens on that port can use the feet.

## Troubleshooting

Start with `py lidar_check.py`. It runs unattended and writes `lidar_report_<date>_<time>.txt` covering power status, USB power-saving, the CP210x driver, which USB controller the LiDAR is on, any USB controllers Windows has flagged, the LiDAR's health, and three timed scans with motor speed per second.

| Symptom | Cause | Fix |
| --- | --- | --- |
| Health ERROR, code 4 | Supply voltage too low (Slamtec FAQ 3.1.2) Connect the LiDAR through a powered USB hub; keep the USB cable under 1 m |
| USB drops a few seconds after a scan starts, no data | Motor/laser start-up current pulls USB power down | Same as above, or a powered USB hub |
| *Write timeout* / *semaphore timeout* | Same, or the CP210x driver | Fix power first; then try Silicon Labs' older CP210x VCP driver |
| *Can't open COMx* (access denied) | RoboStudio or another bridge has the port | Close them; **Q** in the menu stops the bridge |
| Feet land in the wrong place | Something moved since calibration | Recalibrate |
| Ghost feet | Something new in the play area | Clear it and recalibrate |
| Game opens on the laptop | Display not extended or wrong screen number | Win+P → Extend; set `SCREEN` in `Floor Games.bat` |
| pip fails building pygame | Original pygame has no wheels for new Python versions | Use `pygame-ce` (already in requirements.txt) |

## Printing the LiDAR clamp

`lidar_clamp/lidar_clamp.stl` holds the C1 down by its two back corners with #8 countersunk wood screws, leaving the sensor sitting directly on the floor so its scan height doesn't change. It fits a C1 base 54.7 mm wide and 23.0 mm tall. Print it lying on its back face (the flat face with the cable slot), no supports, PETG or PLA, 4 walls, 30% infill.
