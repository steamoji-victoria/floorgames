# Steamoji Victoria floor games

Interactive projected floor games for kids. A Slamtec RPLIDAR C1 lying on the floor spots feet, a Windows laptop turns them into game input, and a projector paints the game onto the floor.

![Floor games](docs/images/floor_games_preview.png)

<a href="https://www.instagram.com/reel/DhD1fI1xjxu/?utm_source=ig_web_copy_link&avpt=MzRlODBiNWFlZA==" target="_blank" rel="noopener noreferrer">View this on a recent Steamoji Victoria IG Reel</a>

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
| `santa_jump.py` | Santa's Sleigh Jump: everyone jumps to hop the sleigh over logs |
| `chimney_drop.py` | Chimney Drop: stomp the glowing chimneys on a 5 x 5 town in 15 seconds |
| `floor_paint.py` | Floor Paint: paint with your feet, with a toolbar, shapes, a floor keyboard for text, and PNG export |
| `lidar_clamp/` | 3D-printable hold-down clamp for the C1 (STL + preview) |
| `SETUP.txt` | Short setup notes |

## Hardware

- Slamtec RPLIDAR C1 with its USB adapter board (460800 baud, CP210x USB-serial) (Amazon Link: https://link.amazon/B0a4mjoQg )
- Windows 10/11 laptop
- Projector, mounted high and angled down at the floor (Front/Ceiling projection mode). Recommend at least 3000 lumens. I used the Epson EpiqVision Flex CO-W01 (Amazon Link: https://link.amazon/B0cD6VO51)
- A powered USB hub (own wall adapter, 5 V 2 A or more) between the laptop and the LiDAR is strongly recommended; see Troubleshooting (Amazon Link: https://link.amazon/B0g0YYfNF)
- Mounting plate for the LiDAR (e.g. 2' x 2' 3/4" plywood board, on rubber feet), and a 3D-printed clamp to hold it down (see [Printing the LiDAR clamp](#printing-the-lidar-clamp) below)

## Setup

1. Install Python 3.12 or newer from python.org (tick **Add python.exe to PATH**).
2. In this folder: `py -m pip install -r requirements.txt` (pyserial, numpy, pygame-ce).
3. Plug in the LiDAR; it should appear in Device Manager as **Silicon Labs CP210x USB to UART Bridge (COMx)**. If not, install the [Silicon Labs CP210x driver](https://www.silabs.com/software-and-tools/usb-to-uart-bridge-vcp-drivers).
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
| 6 | Santa's Sleigh Jump |
| 7 | Chimney Drop |
| 8 | Floor Paint |
| 9 | Scratch mouse, move only |
| 0 | Scratch mouse, move + click |
| C | Calibrate |
| Q | Quit (stops the bridge) |

In a game: **Esc** menu, **R** reset, **D** show detected feet, **C** show calibration targets, **Space** starts a Bubble Blitz or Chimney Drop round. Dragging the laptop's mouse acts as a test foot, so games can be tried without the LiDAR.

### The games

| | |
| --- | --- |
| ![Bubbles](docs/images/game_bubbles.png)<br>**1 Bubbles:** stomp the Steamoji bubbles as they drift across the floor. | ![Bubble Blitz](docs/images/game_bubble_blitz.png)<br>**2 Bubble Blitz:** pop as many bubbles as you can in 15 seconds. |
| ![Football](docs/images/game_football.png)<br>**3 Football:** kick two balls into the nets. | ![Footprints](docs/images/game_footprints.png)<br>**4 Footprints:** coloured footprints follow each person and fade. |
| ![Brick breaker](docs/images/game_brick_breaker.png)<br>**5 Brick breaker:** move the paddle with your feet. | ![Santa's Sleigh Jump](docs/images/game_santa_jump.png)<br>**6 Santa's Sleigh Jump:** everyone jumps to hop the sleigh over logs. |
| ![Chimney Drop](docs/images/game_chimney_drop.png)<br>**7 Chimney Drop:** stomp the glowing chimneys in 15 seconds. | ![Floor Paint](docs/images/game_floor_paint.png)<br>**8 Floor Paint:** paint the floor with your feet. |

### Santa's Sleigh Jump

Santa's sleigh races along a snowy street at night, and logs roll towards it. The LiDAR scans just above the floor, so it sees the players' legs; the first scan in which most of the legs have vanished (everyone's feet left the floor) makes the sleigh jump, usually within a tenth of a second. Jumping again while the sleigh is in the air gives a **double jump** that takes it higher and keeps it up longer. It works for one child or a group jumping together. Players stand on the floor to start, have 3 lives, and score a point per log; the road speeds up slowly. A **JUMP!** cue appears as each log arrives. **Space** also jumps (twice for a double jump); with the mouse, hold the button down and let go to jump.

If jumps are missed or happen on their own, adjust `DROP_TO` and `SCANS_TO_JUMP` at the top of `santa_jump.py`; `RISE_TIME`, `FALL_TIME`, `CUE_SECONDS` and `DOUBLE_JUMP` set how the jump feels. The *legs seen* number in the bottom corner shows what the game is counting.

### Chimney Drop

A top-down town of 5 x 5 houses. Two chimneys glow at a time; jumping onto a glowing house delivers its present and lights another. Players stand in the START circle, then have 15 seconds; the best score of the day is shown. `LIT_AT_ONCE` sets how many chimneys glow together (1 suits a single player).

### Floor Paint

Recommendation: Print off the keyboard shortcuts and hide the toolbar, so that someone can change the tools while the kids focus on drawing, etc. Toolbar button accuracy is challenging with feet.

The left 10% of the picture is a toolbar; stepping on a button uses it:

| Button | What it does |
| --- | --- |
| Brush, Circle, Square, Aa (text) | Choose the tool |
| 8 colours | Choose the colour (white works as an eraser) |
| Size | Cycles small, medium, large |
| Undo / Save | Stand on it for a moment. Save writes `paintings/painting_<date>_<time>.png` |
| Clear | Stand on it for 1.5 s (Undo brings the picture back) |
| Logo / HIDE (top) | Stand on it for a moment to hide the toolbar and paint the whole floor; a small **TOOLS** tab in the corner brings it back |

- **Brush:** every foot on the canvas paints.
- **Circle / Square:** stand still and a shape appears under you, growing while you stay; step off to drop it.
- **Text:** a large keyboard appears on the floor. Stand on a letter briefly to type it, then **DONE**, then stand where the words should go. The laptop keyboard types too.

**Laptop keyboard.** A grown-up at the laptop can take over at any time; press **H** to show this list on the floor. Each toolbar button also shows its key in its corner.

| Key | What it does |
| --- | --- |
| B, O, Q | Brush, circle, square |
| T or Enter | Text tool: type on the laptop |
| 1–8 | Colours: black, white, red, orange, yellow, green, blue, pink |
| [ ] or - = | Smaller / bigger |
| Z | Undo |
| S | Save a PNG |
| Delete or R | Clear (Z brings it back) |
| While typing | Enter = done; Enter again = put it in the middle (or click or stand where it goes); Backspace edits; Esc stops typing |
| Ctrl+Z, Ctrl+S | Undo and save, even while typing |
| Tab | Hide or show the toolbar |
| H | Show or hide the shortcut list |
| D, C | Show detected feet, calibration targets |
| Esc | Quit (when not typing) |

The mouse works like a foot: drag to paint, click toolbar buttons, and click to place finished text.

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
| Health ERROR, code 4 | Supply voltage too low (Slamtec FAQ 3.1.2) | Connect the LiDAR through a powered USB hub; keep the USB cable under 1 m |
| USB drops a few seconds after a scan starts, no data | Motor/laser start-up current pulls USB power down | Same as above, or a powered USB hub |
| *Write timeout* / *semaphore timeout* | Same, or the CP210x driver | Fix power first; then try Silicon Labs' older [CP210x VCP driver](https://www.silabs.com/software-and-tools/usb-to-uart-bridge-vcp-drivers) |
| *Can't open COMx* (access denied) | RoboStudio or another bridge has the port | Close them; **Q** in the menu stops the bridge |
| Feet land in the wrong place | Something moved since calibration | Recalibrate |
| Ghost feet | Something new in the play area | Clear it and recalibrate |
| Game opens on the laptop | Display not extended or wrong screen number | Win+P → Extend; set `SCREEN` in `Floor Games.bat` |
| pip fails building pygame | Original pygame has no wheels for new Python versions | Use `pygame-ce` (already in requirements.txt) |

## Printing the LiDAR clamp

`lidar_clamp/lidar_clamp.stl` holds the C1 down by its two back corners with #8 countersunk wood screws, leaving the sensor sitting directly on the floor so its scan height doesn't change. It fits a C1 base 54.7 mm wide and 23.0 mm tall. Print it lying on its back face (the flat face with the cable slot), no supports, PETG or PLA, 4 walls, 30% infill.
