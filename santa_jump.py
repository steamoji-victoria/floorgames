#!/usr/bin/env python3
"""
Santa's Sleigh Jump - Santa races through a snowy town at night. Logs roll onto the road:
everyone JUMPS to make the sleigh hop over them.

How the jump is spotted: the LiDAR scans just above the floor, so while kids stand in the
play area it sees their legs. The first scan where most of the legs have vanished (everyone's
feet left the floor) makes the sleigh jump. Works for one kid or a whole group jumping together.
Jump again while the sleigh is in the air for a DOUBLE JUMP that takes it higher.

Flow:  stand on the floor to start -> 3-2-1 -> jump the logs (3 lives) -> your score -> again.

Run:  py santa_jump.py --display 1        (needs lidar_bridge.py running)
Keys: Space = jump (press again in the air to double jump; also starts), R = back to the
      start screen, C targets, D feet, Esc quit.
      Mouse: hold the button down (a foot on the floor), let go to jump.
"""

import math
import random
from collections import deque

import pygame

from floor_common import BLUE, RED, STEAMOJI, WHITE, YELLOW, draw_text, load_badge, run_game

# ---------------- Settings ----------------
LIVES = 3
START_SPEED = 0.28          # road speed at the start, screen widths per second
TOP_SPEED = 0.50            # it speeds up a little with every log jumped, up to this
SPEED_STEP = 0.012
JUMP_HEIGHT = 0.28          # how high one jump goes, fraction of screen height
RISE_TIME = 0.36            # seconds to the top: short, so the sleigh leaps the moment you do
FALL_TIME = 0.85            # seconds back down: longer, so it hangs in the air (kinder timing)
DOUBLE_JUMP = True          # jump again in mid-air to go higher
DOUBLE_BOOST = 0.9          # strength of the second jump compared with the first
JUMP_BUFFER = 0.15          # a jump spotted this soon before landing still happens on landing
CUE_SECONDS = 0.8           # "JUMP!" shows this long before a log reaches the sleigh
HITBOX = (0.35, 1.2)        # part of the sleigh (front to back, in sleigh sizes) that can hit a log
START_DWELL = 1.0           # seconds someone must stand on the floor to start
COUNTDOWN = 3
RESULT_SECONDS = 6

# Jump detection - tune these if jumps are missed or happen by themselves.
BASELINE_WINDOW = 1.0       # look back this far to see how many legs are normally on the floor
DROP_TO = 0.4               # jump when legs on the floor fall to this fraction of normal (2 legs -> 0, 5 -> 2)
SCANS_TO_JUMP = 1           # scans in a row with the legs gone before jumping (2 = steadier but ~0.1 s slower)
MOUSE_SEEN = 0.12           # testing with the mouse (no LiDAR): a released button counts after this long

NIGHT_TOP, NIGHT_BOTTOM = (6, 8, 30), (34, 40, 100)
SNOW = (215, 225, 245)
SNOW_SHADE = (160, 175, 215)
WINDOW_LIT = (255, 205, 110)
WINDOW_DARK = (30, 34, 60)


class JumpDetector:
    """Counts legs on the floor and reports a jump when most of them vanish at once.

    With the LiDAR it works scan by scan (straight from the bridge, about 10 a second), so a
    jump is spotted in the very first scan after the feet leave the floor. Without the LiDAR
    it falls back to the tracked feet, which is how the mouse test-foot works.
    """

    def __init__(self):
        self.history = deque()
        self.count = self.normal = 0
        self.low = False
        self.low_scans = 0
        self.last_scan = -1.0
        self.jump_ready = False

    def check(self, count, now, recent):
        self.count = count
        self.history.append((now, count))
        while self.history and self.history[0][0] < now - BASELINE_WINDOW:
            self.history.popleft()
        # "Normal" = most legs seen lately, leaving out the last moment (the jump itself).
        self.normal = max((c for t, c in self.history if t < now - recent), default=0)
        low = self.normal >= 1 and count <= int(self.normal * DROP_TO)
        self.low_scans = self.low_scans + 1 if low else 0
        if low and not self.low and self.low_scans >= SCANS_TO_JUMP:
            self.jump_ready = True                    # one jump per take-off
            self.low = True
        elif not low:
            self.low = False

    def on_scan(self, points, now):
        self.last_scan = now
        self.check(len(points), now, recent=0.15)

    def update(self, feet, now):
        """Call every frame. Returns True once for each jump spotted."""
        if now - self.last_scan > 0.5:                # no LiDAR scans coming in: use the mouse foot
            self.check(sum(1 for f in feet if now - f.seen < MOUSE_SEEN), now, recent=MOUSE_SEEN * 1.5)
        jumped, self.jump_ready = self.jump_ready, False
        return jumped


class Scenery:
    """A row of houses that scrolls past at a fraction of the road speed (parallax)."""

    def __init__(self, w, h, base_y, near):
        self.w, self.h, self.base_y, self.near = w, h, base_y, near
        self.houses = []
        x = -0.1 * w
        while x < w * 1.3:
            self.houses.append(self.new_house(x))
            x += self.houses[-1]["w"] + random.uniform(0.01, 0.06) * w

    def new_house(self, x):
        w, h = self.w, self.h
        if self.near:
            hw, hh = random.uniform(0.11, 0.18) * w, random.uniform(0.17, 0.27) * h
        else:
            hw, hh = random.uniform(0.07, 0.12) * w, random.uniform(0.10, 0.20) * h
        cols, rows = max(2, int(hw / (0.045 * w))), max(1, int(hh / (0.09 * h)))
        return {
            "x": x, "w": hw, "h": hh, "roof": random.uniform(0.35, 0.55) * hw,
            "wall": random.choice([(70, 45, 60), (52, 60, 92), (88, 60, 48), (45, 70, 70), (95, 85, 110)]),
            "lit": [[random.random() < 0.65 for _ in range(cols)] for _ in range(rows)],
            "chimney": random.uniform(0.15, 0.7),
            "lights": self.near and random.random() < 0.6,
        }

    def update(self, dx):
        for house in self.houses:
            house["x"] -= dx
        if self.houses and self.houses[0]["x"] + self.houses[0]["w"] < -0.05 * self.w:
            self.houses.pop(0)
            last = self.houses[-1]
            self.houses.append(self.new_house(last["x"] + last["w"] + random.uniform(0.01, 0.06) * self.w))

    def draw(self, surf, now):
        for hs in self.houses:
            x, y, hw, hh = hs["x"], self.base_y - hs["h"], hs["w"], hs["h"]
            apex = (x + hw / 2, y - hs["roof"] * 0.7)
            if not self.near:                       # far away: dark silhouettes with a few lights
                pygame.draw.rect(surf, (20, 24, 58), (x, y, hw, hh))
                pygame.draw.polygon(surf, (20, 24, 58), [(x - 4, y), apex, (x + hw + 4, y)])
                for r, row in enumerate(hs["lit"]):
                    for c, lit in enumerate(row):
                        if lit and (r + c) % 2:
                            wx = x + hw * (c + 0.5) / len(row)
                            pygame.draw.rect(surf, (150, 120, 70), (wx - 4, y + hh * (r + 0.4) / len(hs["lit"]), 8, 10))
                continue
            cx = x + hw * hs["chimney"]
            pygame.draw.rect(surf, (90, 50, 45), (cx, y - hs["roof"] * 0.55, hw * 0.09, hs["roof"] * 0.55))
            pygame.draw.rect(surf, SNOW, (cx - 3, y - hs["roof"] * 0.55 - 5, hw * 0.09 + 6, 7))
            pygame.draw.rect(surf, hs["wall"], (x, y, hw, hh))
            roof = [(x - hw * 0.07, y + 2), apex, (x + hw * 1.07, y + 2)]
            pygame.draw.polygon(surf, (40, 30, 45), roof)
            pygame.draw.lines(surf, SNOW, False, roof, max(4, int(self.h * 0.012)))
            rows, cols = len(hs["lit"]), len(hs["lit"][0])
            ww, wh = hw / cols * 0.45, hh / rows * 0.38
            for r, row in enumerate(hs["lit"]):
                for c, lit in enumerate(row):
                    wx = x + hw * (c + 0.5) / cols - ww / 2
                    wy = y + hh * (r + 0.3) / rows
                    pygame.draw.rect(surf, WINDOW_LIT if lit else WINDOW_DARK, (wx, wy, ww, wh))
                    pygame.draw.line(surf, hs["wall"], (wx + ww / 2, wy), (wx + ww / 2, wy + wh), 2)
            dw = hw * 0.16
            pygame.draw.rect(surf, (60, 30, 25), (x + hw * 0.5 - dw / 2, self.base_y - hh * 0.32, dw, hh * 0.32))
            pygame.draw.circle(surf, (40, 120, 60), (int(x + hw * 0.5), int(self.base_y - hh * 0.2)), int(dw * 0.3), 4)
            if hs["lights"]:                          # string of coloured bulbs along the roof edge
                for i in range(13):
                    a = i / 12
                    p0, p1 = (roof[0], roof[1]) if a < 0.5 else (roof[1], roof[2])
                    k = a * 2 if a < 0.5 else (a - 0.5) * 2
                    bx, by = p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k + 9
                    glow = 0.75 + 0.25 * math.sin(now * 1.5 + i)          # gentle, slow shimmer
                    col = tuple(int(v * glow) for v in STEAMOJI[i % len(STEAMOJI)])
                    pygame.draw.circle(surf, col, (int(bx), int(by)), max(3, int(self.h * 0.007)))


class Particle:
    def __init__(self, x, y, colour, speed):
        a = random.uniform(math.pi * 0.9, math.pi * 2.1)
        v = random.uniform(0.3, 1.0) * speed
        self.x, self.y, self.vx, self.vy = x, y, math.cos(a) * v, math.sin(a) * v
        self.colour, self.life = colour, 1.0

    def update(self, dt, g):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += g * dt
        self.life -= dt * 1.2


def make_sleigh(s):
    """Santa in his sleigh, facing right, drawn once onto a transparent surface. s = size unit (px)."""
    surf = pygame.Surface((int(1.75 * s), int(1.35 * s)), pygame.SRCALPHA)
    P = lambda *pts: [(px * s, py * s) for px, py in pts]
    gold, red, dark_red = YELLOW, (205, 35, 40), (140, 20, 30)
    # sack of presents behind Santa
    pygame.draw.circle(surf, (120, 80, 45), (int(0.33 * s), int(0.5 * s)), int(0.24 * s))
    pygame.draw.rect(surf, (40, 140, 70), (0.2 * s, 0.17 * s, 0.2 * s, 0.17 * s))
    pygame.draw.rect(surf, YELLOW, (0.28 * s, 0.17 * s, 0.04 * s, 0.17 * s))
    # Santa
    pygame.draw.circle(surf, red, (int(0.78 * s), int(0.62 * s)), int(0.25 * s))
    pygame.draw.line(surf, red, (0.85 * s, 0.58 * s), (1.22 * s, 0.6 * s), int(0.11 * s))
    pygame.draw.circle(surf, (25, 25, 25), (int(1.24 * s), int(0.6 * s)), int(0.065 * s))
    pygame.draw.circle(surf, (245, 195, 160), (int(0.82 * s), int(0.3 * s)), int(0.13 * s))
    pygame.draw.polygon(surf, WHITE, P((0.7, 0.33), (0.96, 0.33), (0.9, 0.55), (0.8, 0.6), (0.72, 0.5)))
    pygame.draw.circle(surf, (40, 30, 30), (int(0.88 * s), int(0.27 * s)), max(2, int(0.022 * s)))
    pygame.draw.polygon(surf, red, P((0.68, 0.22), (0.97, 0.22), (0.62, 0.0)))
    pygame.draw.rect(surf, WHITE, (0.66 * s, 0.19 * s, 0.33 * s, 0.07 * s), border_radius=int(0.03 * s))
    pygame.draw.circle(surf, WHITE, (int(0.6 * s), int(0.03 * s)), int(0.055 * s))
    # sleigh body
    body = P((0.06, 0.42), (0.2, 1.08), (1.3, 1.08), (1.58, 0.72), (1.48, 0.62), (1.24, 0.8), (0.48, 0.8), (0.38, 0.42))
    pygame.draw.polygon(surf, red, body)
    pygame.draw.polygon(surf, dark_red, body, max(2, int(0.03 * s)))
    pygame.draw.line(surf, gold, (0.22 * s, 0.98 * s), (1.32 * s, 0.98 * s), max(3, int(0.045 * s)))
    pygame.draw.circle(surf, gold, (int(0.25 * s), int(0.62 * s)), int(0.07 * s), max(2, int(0.025 * s)))
    # runners
    t = max(3, int(0.05 * s))
    for x in (0.38, 1.12):
        pygame.draw.line(surf, gold, (x * s, 1.06 * s), (x * s, 1.24 * s), t)
    pygame.draw.line(surf, gold, (0.05 * s, 1.26 * s), (1.45 * s, 1.26 * s), t)
    pygame.draw.arc(surf, gold, (1.3 * s, 0.98 * s, 0.32 * s, 0.32 * s), -math.pi / 2, math.pi * 0.6, t)
    return surf


class SantaJump:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.ground = int(h * 0.88)                  # where the runners touch the road
        self.unit = int(h * 0.17)                    # sleigh size
        self.sleigh = make_sleigh(self.unit)
        self.sx = int(w * 0.12)
        self.log_r = int(h * 0.045)
        self.g_up = 2 * JUMP_HEIGHT * h / RISE_TIME ** 2      # strong pull on the way up: a quick leap
        self.g_down = 2 * JUMP_HEIGHT * h / FALL_TIME ** 2    # gentle on the way down: hang time
        self.v0 = self.g_up * RISE_TIME
        self.moon = load_badge(int(h * 0.2))
        gr = int(h * 0.2)
        self.glow = pygame.Surface((gr * 2, gr * 2), pygame.SRCALPHA)
        for i, a in enumerate((7, 12, 18)):
            pygame.draw.circle(self.glow, (200, 210, 255, a), (gr, gr), int(gr * (0.86 - i * 0.12)))
        self.sky = pygame.Surface((w, h))
        for y in range(h):
            k = min(1.0, y / (h * 0.75))
            pygame.draw.line(self.sky, [int(a + (b - a) * k) for a, b in zip(NIGHT_TOP, NIGHT_BOTTOM)], (0, y), (w, y))
        self.stars = [(random.uniform(0, w), random.uniform(0, h * 0.5), random.uniform(1, 2.6), random.uniform(0, 6))
                      for _ in range(90)]
        self.flakes = [[random.uniform(0, w), random.uniform(0, h), random.uniform(2, 5)] for _ in range(110)]
        self.far = Scenery(w, h, int(h * 0.72), near=False)
        self.near = Scenery(w, h, int(h * 0.76), near=True)
        self.detector = JumpDetector()
        self.best = 0
        self.now = 0.0
        self.reset()

    def reset(self):
        self.logs, self.particles, self.popups = [], [], []
        self.score, self.lives = 0, LIVES
        self.y_off = self.vy = 0.0
        self.jumps, self.buffered = 0, -1.0
        self.hurt_until = 0.0
        self.speed = START_SPEED
        self.next_gap = self.w * 0.6
        self.track = 0.0
        self.state, self.t0, self.dwell = "ready", self.now, 0.0

    def go(self, state):
        self.state, self.t0 = state, self.now

    def on_scan(self, points, now):
        self.detector.on_scan(points, now)

    def jump(self):
        if self.state != "play":
            return
        if self.y_off <= 0:
            self.vy, self.y_off, self.jumps = self.v0, 0.001, 1
        elif DOUBLE_JUMP and self.jumps == 1:
            self.vy, self.jumps = self.v0 * DOUBLE_BOOST, 2
            x, y = self.sx + self.unit * 0.8, self.ground - self.y_off
            self.particles += [Particle(x, y, random.choice([YELLOW, WHITE, (255, 230, 150)]), self.h * 0.5)
                               for _ in range(22)]
            self.popups.append([x + self.unit * 1.9, y - self.unit * 0.7, 0.9, "DOUBLE JUMP!"])
        else:
            self.buffered = self.now                  # too late for another: jump as soon as it lands

    def on_key(self, key):
        if key == pygame.K_SPACE:
            if self.state == "ready":
                self.go("countdown")
            else:
                self.jump()

    def sleigh_box(self):
        """The part of the sleigh that can hit a log (a bit smaller than the picture, to be kind)."""
        s = self.unit
        bottom = self.ground - self.y_off
        return pygame.Rect(self.sx + int(HITBOX[0] * s), int(bottom - 0.4 * s), int((HITBOX[1] - HITBOX[0]) * s), int(0.4 * s))

    # ------------------------------------------------------------ update
    def update(self, dt, feet, now):
        self.now = now
        t = now - self.t0
        jumped = self.detector.update(feet, now)
        playing = self.state == "play"
        v = self.speed * self.w if playing else 0.12 * self.w

        self.far.update(v * 0.3 * dt)
        self.near.update(v * 0.6 * dt)
        self.track = (self.track + v * dt) % (self.w * 0.08)
        for f in self.flakes:
            f[1] += f[2] * 18 * dt
            f[0] -= (v * 0.15 + 10) * dt
            if f[1] > self.h or f[0] < 0:
                f[0], f[1] = random.uniform(0, self.w * 1.1), -5
        for p in self.particles:
            p.update(dt, self.h * 1.5)
        self.particles = [p for p in self.particles if p.life > 0]
        for p in self.popups:
            p[1] -= self.h * 0.12 * dt
            p[2] -= dt
        self.popups = [p for p in self.popups if p[2] > 0]

        if self.y_off > 0:                                     # in the air
            self.y_off += self.vy * dt
            self.vy -= (self.g_up if self.vy > 0 else self.g_down) * dt
            if self.y_off <= 0:
                self.y_off = self.vy = 0.0
                self.jumps = 0
                if now - self.buffered < JUMP_BUFFER:
                    self.jump()

        if self.state == "ready":
            self.dwell = self.dwell + dt if self.detector.count > 0 else max(0.0, self.dwell - dt)
            if self.dwell >= START_DWELL:
                self.go("countdown")
        elif self.state == "countdown":
            if t >= COUNTDOWN:
                self.go("play")
        elif self.state == "play":
            if jumped:
                self.jump()
            self.play_logs(dt, v, now)
        elif self.state == "crashed":
            if t >= 2.0:
                self.go("result")
        elif self.state == "result":
            if t >= RESULT_SECONDS:
                self.reset()

    def play_logs(self, dt, v, now):
        self.next_gap -= v * dt
        if self.next_gap <= 0:
            self.logs.append({"x": self.w + self.log_r * 2, "passed": False})
            air = v * (RISE_TIME + FALL_TIME)                  # room to land before the next log
            self.next_gap = random.uniform(air + 0.25 * self.w, air + 0.75 * self.w)
        box = self.sleigh_box()
        for log in self.logs[:]:
            log["x"] -= v * dt
            lx, ly, r = log["x"], self.ground - self.log_r, self.log_r
            nx, ny = max(box.left, min(lx, box.right)), max(box.top, min(ly, box.bottom))
            if now > self.hurt_until and math.hypot(lx - nx, ly - ny) < r * 0.9:
                self.logs.remove(log)
                self.particles += [Particle(lx, ly, random.choice([(120, 80, 40), (170, 120, 70), SNOW]), self.h * 0.6)
                                   for _ in range(26)]
                self.lives -= 1
                self.hurt_until = now + 1.5
                if self.lives <= 0:
                    self.new_best = self.score > self.best
                    self.best = max(self.best, self.score)
                    self.go("crashed")
                    return
                continue
            if not log["passed"] and lx + r < box.left:
                log["passed"] = True
                self.score += 1
                self.speed = min(TOP_SPEED, self.speed + SPEED_STEP)
                self.popups.append([lx, ly - r * 2, 1.0, "+1"])
            if lx < -r * 2:
                self.logs.remove(log)

    # ------------------------------------------------------------ draw
    def draw(self, surf):
        w, h, now = self.w, self.h, self.now
        t = now - self.t0
        big, mid, small = int(h * 0.12), int(h * 0.065), int(h * 0.042)

        surf.blit(self.sky, (0, 0))
        for x, y, r, ph in self.stars:
            b = int(170 + 70 * math.sin(now * 1.2 + ph))
            pygame.draw.circle(surf, (b, b, min(255, b + 30)), (int(x), int(y)), int(r))
        if self.moon:                                  # the round Steamoji Victoria logo is the moon
            mx, my = int(w * 0.9), int(h * 0.15)
            surf.blit(self.glow, self.glow.get_rect(center=(mx, my)))
            surf.blit(self.moon, self.moon.get_rect(center=(mx, my)))
        self.far.draw(surf, now)
        pygame.draw.rect(surf, SNOW_SHADE, (0, int(h * 0.72), w, int(h * 0.04)))
        self.near.draw(surf, now)
        pygame.draw.rect(surf, SNOW, (0, int(h * 0.76), w, h))
        pygame.draw.rect(surf, (185, 198, 230), (0, self.ground - int(h * 0.01), w, int(h * 0.06)))
        step = w * 0.08
        x = -self.track
        while x < w:                                   # marks in the snow show the speed
            pygame.draw.line(surf, SNOW_SHADE, (x, self.ground + h * 0.03), (x + step * 0.35, self.ground + h * 0.03), 4)
            x += step

        for log in self.logs:
            lx, ly, r = int(log["x"]), self.ground - self.log_r, self.log_r
            pygame.draw.ellipse(surf, SNOW_SHADE, (lx - r, self.ground - 6, r * 2, 12))
            pygame.draw.circle(surf, (95, 60, 30), (lx, ly), r)
            pygame.draw.circle(surf, (175, 125, 75), (lx, ly), int(r * 0.78))
            pygame.draw.circle(surf, (140, 95, 55), (lx, ly), int(r * 0.5), 3)
            pygame.draw.circle(surf, (140, 95, 55), (lx, ly), int(r * 0.22), 3)
            pygame.draw.ellipse(surf, WHITE, (lx - r * 0.8, ly - r * 1.12, r * 1.6, r * 0.6))

        # shadow, then the sleigh (see-through for a moment after a crash)
        sw = int(self.unit * 1.3 * max(0.4, 1 - self.y_off / (h * 0.5)))
        pygame.draw.ellipse(surf, SNOW_SHADE, (self.sx + int(self.unit * 0.8) - sw // 2, self.ground - 5, sw, 12))
        img = pygame.transform.rotate(self.sleigh, max(-8, min(12, self.vy / self.v0 * 10)))
        img.set_alpha(110 if now < self.hurt_until else 255)
        surf.blit(img, img.get_rect(midbottom=(self.sx + int(self.unit * 0.85), self.ground - int(self.y_off) + 4)))

        for p in self.particles:
            pygame.draw.circle(surf, p.colour, (int(p.x), int(p.y)), max(1, int(8 * p.life)))
        for x, y, life, text in self.popups:
            draw_text(surf, text, small, YELLOW, (int(x), int(y)))
        for x, y, r in self.flakes:
            pygame.draw.circle(surf, WHITE, (int(x), int(y)), int(r))

        if self.state == "play":
            draw_text(surf, f"Logs jumped: {self.score}", mid, WHITE, (w // 2, int(h * 0.06)))
            for i in range(LIVES):
                cx = int(w * 0.04 + i * h * 0.075)
                col = RED if i < self.lives else (60, 60, 90)
                pygame.draw.rect(surf, col, (cx, int(h * 0.03), int(h * 0.055), int(h * 0.055)), border_radius=4)
                pygame.draw.rect(surf, YELLOW if i < self.lives else (90, 90, 120),
                                 (cx + int(h * 0.023), int(h * 0.03), int(h * 0.01), int(h * 0.055)))
            ahead = [lg["x"] for lg in self.logs if lg["x"] + self.log_r > self.sleigh_box().right]
            if ahead and self.y_off <= 0:
                secs = (min(ahead) - self.log_r - self.sleigh_box().right) / (self.speed * w)
                if 0 < secs < CUE_SECONDS:
                    draw_text(surf, "JUMP!", big, YELLOW, (int(w * 0.5), int(h * 0.42)))
        elif self.state == "ready":
            pygame.draw.rect(surf, BLUE, (int(w * 0.14), int(h * 0.04), int(w * 0.66), int(h * 0.42)), border_radius=24)
            draw_text(surf, "SANTA'S SLEIGH JUMP", int(h * 0.095), YELLOW, (int(w * 0.47), int(h * 0.12)))
            draw_text(surf, "Stand in the snow. When a log comes... everybody JUMP!", small, WHITE,
                      (int(w * 0.47), int(h * 0.22)))
            bar_w, bx = int(w * 0.36), int(w * 0.47 - w * 0.18)
            pygame.draw.rect(surf, (25, 28, 80), (bx, int(h * 0.28), bar_w, 22), border_radius=11)
            pygame.draw.rect(surf, YELLOW, (bx, int(h * 0.28), int(bar_w * min(1, self.dwell / START_DWELL)), 22),
                             border_radius=11)
            draw_text(surf, "Step onto the floor to start", small, WHITE, (int(w * 0.47), int(h * 0.345)))
            if self.best:
                draw_text(surf, f"Best today: {self.best}", small, (190, 200, 240), (int(w * 0.47), int(h * 0.41)))
        elif self.state == "countdown":
            n = COUNTDOWN - int(t)
            draw_text(surf, str(n), int(big * 1.8 * (1 + 0.5 * (t % 1))), STEAMOJI[n % len(STEAMOJI)], (w // 2, int(h * 0.4)))
            draw_text(surf, "Practise a jump!", mid, WHITE, (w // 2, int(h * 0.6)))
        elif self.state == "crashed":
            draw_text(surf, "Whoa! The sleigh is stuck!", mid, YELLOW, (w // 2, int(h * 0.4)))
        elif self.state == "result":
            pygame.draw.rect(surf, BLUE, (w // 2 - int(w * 0.25), int(h * 0.1), int(w * 0.5), int(h * 0.5)), border_radius=24)
            draw_text(surf, "You jumped", mid, WHITE, (w // 2, int(h * 0.19)))
            draw_text(surf, str(self.score), int(big * 1.6), YELLOW, (w // 2, int(h * 0.34)))
            draw_text(surf, "logs!", mid, WHITE, (w // 2, int(h * 0.48)))
            label = "BEST TODAY!" if self.new_best and self.score else f"Best today: {self.best}"
            draw_text(surf, label, small, YELLOW if self.new_best else (190, 200, 240), (w // 2, int(h * 0.56)))

        # small legs-on-the-floor readout, handy when checking the jump detection
        draw_text(surf, f"legs seen: {self.detector.count}", int(h * 0.025), (120, 130, 170), (int(w * 0.93), int(h * 0.97)))


if __name__ == "__main__":
    run_game(SantaJump, "Santa's Sleigh Jump")
