#!/usr/bin/env python3
"""
Chimney Drop - you are Santa above a snowy neighbourhood of 5 x 5 houses. A chimney lights up:
jump onto that house to drop a present down it, then race to the next glowing chimney.
Deliver as many presents as you can in 15 seconds.

Flow:  stand in the START circle -> 3-2-1 -> 15 s of deliveries -> your score -> START again.

Run:  py chimney_drop.py --display 1        (needs lidar_bridge.py running)
Keys: Space = start, R = back to the start screen, C targets, D feet, Esc quit.
      Mouse drag = a foot.
"""

import math
import random

import pygame

from floor_common import BLUE, RED, STEAMOJI, WHITE, YELLOW, draw_text, load_badge, run_game

# ---------------- Settings ----------------
GAME_SECONDS = 15
GRID = 5                    # 5 x 5 houses
LIT_AT_ONCE = 2             # chimneys glowing at the same time (2 keeps a group busy; 1 for a single player)
ARM_TIME = 0.25             # a new chimney can't be hit for this long (stops a foot already there scoring)
COUNTDOWN = 3
START_DWELL = 0.6
RESULT_SECONDS = 5

YARD = (34, 42, 84)
STREET = (16, 18, 38)
SNOW = (215, 225, 245)
ROOFS = [(150, 50, 55), (60, 80, 130), (110, 75, 55), (50, 100, 80), (120, 100, 140), (90, 95, 110)]


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def draw_present(surf, cx, cy, size, colour):
    r = pygame.Rect(0, 0, size, int(size * 0.85))
    r.center = (cx, cy)
    pygame.draw.rect(surf, colour, r, border_radius=max(2, size // 10))
    pygame.draw.rect(surf, YELLOW, (cx - size // 10, r.top, max(2, size // 5), r.height))
    pygame.draw.rect(surf, YELLOW, (r.left, cy - size // 12, r.width, max(2, size // 6)))
    pygame.draw.circle(surf, YELLOW, (cx - size // 6, r.top - size // 10), max(2, size // 7), max(2, size // 16))
    pygame.draw.circle(surf, YELLOW, (cx + size // 6, r.top - size // 10), max(2, size // 7), max(2, size // 16))


class House:
    def __init__(self, rect, row, col):
        self.rect, self.row, self.col = rect, row, col
        self.roof = random.choice(ROOFS)
        cw, ch = rect.width, rect.height
        side = random.choice((0.22, 0.72))
        self.chimney = pygame.Rect(0, 0, int(cw * 0.13), int(ch * 0.3))
        self.chimney.center = (rect.left + int(cw * side) + int(cw * 0.06), rect.top + int(ch * 0.27))
        self.lit_at = None          # time this chimney lit up (None = not lit)
        self.delivered = False
        self.gift_colour = random.choice(STEAMOJI)


class ChimneyDrop:
    def __init__(self, w, h):
        self.w, self.h = w, h
        top = int(h * 0.1)
        cw, ch = (w * 0.94) / GRID, (h * 0.88) / GRID
        gx, gy = cw * 0.14, ch * 0.17                   # street widths
        self.houses = []
        for r in range(GRID):
            for c in range(GRID):
                rect = pygame.Rect(int(w * 0.03 + c * cw + gx / 2), int(top + r * ch + gy / 2), int(cw - gx), int(ch - gy))
                self.houses.append(House(rect, r, c))
        self.hit_pad = int(min(gx, gy) / 2)              # a foot just off the roof still counts
        self.badge = load_badge(int(h * 0.075))
        self.town = self.draw_town(top, cw, ch)
        self.dim = pygame.Surface((w, h), pygame.SRCALPHA)
        self.dim.fill((8, 10, 28, 185))
        self.best = 0
        self.now = 0.0
        self.reset()

    def draw_town(self, top, cw, ch):
        """The streets, yards, trees and roofs never change, so draw them once."""
        w, h = self.w, self.h
        town = pygame.Surface((w, h))
        town.fill(STREET)
        for r in range(GRID + 1):                       # dashed centre lines on the streets
            y = int(top + r * ch)
            for x in range(0, w, 60):
                pygame.draw.line(town, (70, 70, 90), (x, y), (x + 28, y), 3)
        for c in range(GRID + 1):
            x = int(w * 0.03 + c * cw)
            for y in range(top, h, 50):
                pygame.draw.line(town, (70, 70, 90), (x, y), (x, y + 22), 3)
        for hs in self.houses:
            yard = hs.rect.inflate(int(cw * 0.1), int(ch * 0.12))
            pygame.draw.rect(town, YARD, yard, border_radius=8)
            for _ in range(2):                          # a couple of snowy trees per yard
                tx = random.choice((yard.left + 12, yard.right - 12))
                ty = random.randint(yard.top + 10, yard.bottom - 10)
                pygame.draw.circle(town, (30, 90, 60), (tx, ty), int(ch * 0.09))
                pygame.draw.circle(town, SNOW, (tx - 3, ty - 3), int(ch * 0.04))
            r = hs.rect
            mid = r.top + r.height // 2
            pygame.draw.rect(town, hs.roof, (r.left, r.top, r.width, r.height // 2))           # sunny side
            pygame.draw.rect(town, shade(hs.roof, 0.7), (r.left, mid, r.width, r.height - r.height // 2))
            for k in range(1, 4):                                                                # shingle rows
                y1 = r.top + r.height * k // 8
                y2 = mid + r.height * k // 8
                pygame.draw.line(town, shade(hs.roof, 0.85), (r.left, y1), (r.right, y1), 2)
                pygame.draw.line(town, shade(hs.roof, 0.6), (r.left, y2), (r.right, y2), 2)
            pygame.draw.line(town, SNOW, (r.left, mid), (r.right, mid), 6)                     # snowy ridge
            pygame.draw.rect(town, SNOW, r, 5, border_radius=3)
            pygame.draw.rect(town, (130, 60, 50), hs.chimney)
            pygame.draw.rect(town, (25, 15, 15), hs.chimney.inflate(-hs.chimney.width // 2, -hs.chimney.height // 2))
        pygame.draw.rect(town, (8, 10, 28), (0, 0, w, top))
        return town

    def reset(self):
        for hs in self.houses:
            hs.lit_at, hs.delivered = None, False
        self.score, self.popups, self.sparks, self.last = 0, [], [], None
        self.state, self.t0, self.dwell = "ready", self.now, 0.0

    def go(self, state):
        self.state, self.t0 = state, self.now

    def on_key(self, key):
        if key == pygame.K_SPACE and self.state == "ready":
            self.go("countdown")

    def start_circle(self):
        return self.w / 2, self.h * 0.55, self.h * 0.17

    def under_foot(self, hs, feet):
        area = hs.rect.inflate(self.hit_pad * 2, self.hit_pad * 2)
        return any(area.collidepoint(f.x, f.y) for f in feet)

    def light_one(self, feet):
        choices = [hs for hs in self.houses
                   if hs.lit_at is None and not hs.delivered and hs is not self.last and not self.under_foot(hs, feet)]
        if not choices:                                       # every house has a present: start a new round of deliveries
            if all(hs.delivered for hs in self.houses):
                self.popups.append([self.w / 2, self.h * 0.5, 2.0, "ALL 25 DELIVERED!"])
            for hs in self.houses:
                hs.delivered = False
            choices = [hs for hs in self.houses if hs.lit_at is None and hs is not self.last and not self.under_foot(hs, feet)]
        if choices:
            random.choice(choices).lit_at = self.now

    # ------------------------------------------------------------ update
    def update(self, dt, feet, now):
        self.now = now
        t = now - self.t0
        for p in self.popups:
            p[1] -= self.h * 0.08 * dt
            p[2] -= dt
        self.popups = [p for p in self.popups if p[2] > 0]
        for s in self.sparks:
            s[0] += s[2] * dt
            s[1] += s[3] * dt
            s[4] -= dt * 1.4
        self.sparks = [s for s in self.sparks if s[4] > 0]

        if self.state == "ready":
            cx, cy, r = self.start_circle()
            inside = any(math.hypot(f.x - cx, f.y - cy) < r for f in feet)
            self.dwell = self.dwell + dt if inside else 0.0
            if self.dwell >= START_DWELL:
                self.go("countdown")
        elif self.state == "countdown":
            if t >= COUNTDOWN:
                for hs in self.houses:
                    hs.lit_at, hs.delivered = None, False
                self.score, self.last = 0, None
                self.go("play")
        elif self.state == "play":
            while sum(hs.lit_at is not None for hs in self.houses) < LIT_AT_ONCE:
                before = sum(hs.lit_at is not None for hs in self.houses)
                self.light_one(feet)
                if sum(hs.lit_at is not None for hs in self.houses) == before:
                    break
            for hs in self.houses:
                if hs.lit_at is not None and now - hs.lit_at > ARM_TIME and self.under_foot(hs, feet):
                    hs.lit_at, hs.delivered, self.last = None, True, hs
                    self.score += 1
                    cx, cy = hs.chimney.center
                    self.popups.append([cx, cy - self.h * 0.03, 0.9, "+1"])
                    for _ in range(18):
                        a, v = random.uniform(0, 2 * math.pi), random.uniform(0.1, 0.35) * self.h
                        self.sparks.append([cx, cy, math.cos(a) * v, math.sin(a) * v, 1.0, random.choice(STEAMOJI + [WHITE])])
            if t >= GAME_SECONDS:
                for hs in self.houses:
                    hs.lit_at = None
                self.new_best = self.score > self.best
                self.best = max(self.best, self.score)
                self.go("timesup")
        elif self.state == "timesup":
            if t >= 1.5:
                self.go("result")
        elif self.state == "result":
            if t >= RESULT_SECONDS:
                self.reset()

    # ------------------------------------------------------------ draw
    def draw(self, surf):
        w, h, now = self.w, self.h, self.now
        t = now - self.t0
        big, mid, small = int(h * 0.13), int(h * 0.065), int(h * 0.042)
        surf.blit(self.town, (0, 0))

        for hs in self.houses:
            cx, cy = hs.chimney.center
            if hs.delivered:
                draw_present(surf, hs.rect.centerx + (hs.rect.width // 5 if cx < hs.rect.centerx else -hs.rect.width // 5),
                             hs.rect.top + int(hs.rect.height * 0.72), int(hs.rect.height * 0.32), hs.gift_colour)
            if hs.lit_at is not None:
                age = now - hs.lit_at
                pulse = 0.5 + 0.5 * math.sin(age * 5)                      # smooth glow, no flashing
                glow = hs.rect.inflate(int(14 + 10 * pulse), int(14 + 10 * pulse))
                pygame.draw.rect(surf, YELLOW, glow, 8, border_radius=10)
                pygame.draw.rect(surf, (255, 150, 40), hs.chimney.inflate(-hs.chimney.width // 2, -hs.chimney.height // 2))
                for k in range(3):                                         # smoke puffs rising
                    a = (age * 0.8 + k / 3) % 1
                    pygame.draw.circle(surf, (200, 205, 225), (int(cx + math.sin(a * 6 + k) * 8), int(cy - a * h * 0.08)),
                                       int(h * 0.012 + a * h * 0.02), 3)
                bob = math.sin(age * 4) * h * 0.012                      # a present waiting to go down
                gx = hs.rect.centerx + (hs.rect.width // 5 if cx < hs.rect.centerx else -hs.rect.width // 5)
                draw_present(surf, gx, int(hs.rect.centery + bob), int(h * 0.07), hs.gift_colour)

        for x, y, vx, vy, life, col in self.sparks:
            pygame.draw.circle(surf, col, (int(x), int(y)), max(1, int(7 * life)))
        for x, y, life, text in self.popups:
            draw_text(surf, text, mid if text == "+1" else big, YELLOW, (int(x), int(y)))

        bar = int(h * 0.1)
        if self.badge:
            surf.blit(self.badge, self.badge.get_rect(center=(int(w * 0.03 + bar * 0.4), bar // 2)))
        if self.state in ("play", "timesup"):
            draw_text(surf, f"Presents: {self.score}", mid, WHITE, (int(w * 0.25), bar // 2))
            left = max(0.0, GAME_SECONDS - t) if self.state == "play" else 0.0
            colour = RED if left <= 5 else YELLOW
            draw_text(surf, f"{math.ceil(left)}", mid, colour, (int(w * 0.92), bar // 2))
            pygame.draw.rect(surf, (40, 44, 80), (int(w * 0.5), bar // 2 - 9, int(w * 0.36), 18), border_radius=9)
            pygame.draw.rect(surf, colour, (int(w * 0.5), bar // 2 - 9, int(w * 0.36 * left / GAME_SECONDS), 18), border_radius=9)
            if self.state == "timesup":
                draw_text(surf, "TIME'S UP!", big, YELLOW, (w // 2, h // 2))
            return

        surf.blit(self.dim, (0, 0))                      # darken the town behind the messages
        if self.state == "ready":
            draw_text(surf, "CHIMNEY DROP", big, YELLOW, (w // 2, int(h * 0.12)))
            draw_text(surf, f"Jump on the glowing chimneys to deliver presents - {GAME_SECONDS} seconds!", small, WHITE,
                      (w // 2, int(h * 0.25)))
            cx, cy, r = self.start_circle()
            pulse = 1 + 0.05 * math.sin(now * 4)
            pygame.draw.circle(surf, BLUE, (int(cx), int(cy)), int(r * pulse))
            pygame.draw.circle(surf, WHITE, (int(cx), int(cy)), int(r * pulse), 6)
            if self.dwell > 0:
                ang = 2 * math.pi * min(1, self.dwell / START_DWELL)
                pygame.draw.arc(surf, YELLOW, (cx - r - 14, cy - r - 14, 2 * r + 28, 2 * r + 28), math.pi / 2 - ang, math.pi / 2, 12)
            draw_text(surf, "STAND HERE", int(h * 0.036), WHITE, (int(cx), int(cy - h * 0.02)))
            draw_text(surf, "TO START", int(h * 0.036), WHITE, (int(cx), int(cy + h * 0.035)))
            if self.best:
                draw_text(surf, f"Best today: {self.best}", small, (190, 200, 240), (w // 2, int(h * 0.88)))
        elif self.state == "countdown":
            n = COUNTDOWN - int(t)
            draw_text(surf, str(n), int(big * 1.6 * (1 + 0.6 * (t % 1))), STEAMOJI[n % len(STEAMOJI)], (w // 2, h // 2))
            draw_text(surf, "Get ready, Santa!", mid, WHITE, (w // 2, int(h * 0.84)))
        elif self.state == "result":
            draw_text(surf, "You delivered", mid, WHITE, (w // 2, int(h * 0.22)))
            draw_text(surf, str(self.score), int(big * 1.8), YELLOW, (w // 2, int(h * 0.46)))
            draw_text(surf, "presents!", mid, WHITE, (w // 2, int(h * 0.68)))
            if self.new_best and self.score:
                draw_text(surf, "BEST TODAY!", mid, YELLOW, (w // 2, int(h * 0.85)))
            else:
                draw_text(surf, f"Best today: {self.best}", small, (190, 200, 240), (w // 2, int(h * 0.85)))


if __name__ == "__main__":
    run_game(ChimneyDrop, "Chimney Drop")
