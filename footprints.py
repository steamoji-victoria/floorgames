#!/usr/bin/env python3
"""
Footprints: everyone leaves a trail of coloured footprints that point the way they walk
and fade away over a few seconds. Each tracked foot gets its own Steamoji colour.

Run:  py footprints.py --display 1         (needs lidar_bridge.py running)
Keys: C targets, D feet, R clear, Esc quit. Mouse drag = walking feet.
"""

import math

import pygame

from floor_common import BACKGROUND, STEAMOJI, draw_text, load_badge, run_game

FADE_SECONDS = 4.0        # how long a footprint takes to fade (3-5)
STRIDE = 0.06             # new print every time a foot moves this far (fraction of screen height)
STEP_SIDE = 0.35          # left/right prints sit this many print-widths either side of the path
PRINT_LEN = 0.09          # footprint length (fraction of screen height)
MAX_PRINTS = 600


def make_print(length, colour, left):
    """A footprint pointing up (toes at the top), on a transparent surface."""
    w = int(length * 0.46)
    surf = pygame.Surface((w, length), pygame.SRCALPHA)
    sole_top = int(length * 0.22)
    pygame.draw.ellipse(surf, colour, (int(w * 0.06), sole_top, int(w * 0.8), int(length * 0.45)))   # ball of foot
    pygame.draw.ellipse(surf, colour, (int(w * 0.2), int(length * 0.58), int(w * 0.6), int(length * 0.4)))  # heel
    pygame.draw.rect(surf, colour, (int(w * 0.25), int(length * 0.5), int(w * 0.5), int(length * 0.2)))     # arch
    toes = [(0.18, 0.13, 0.13), (0.38, 0.06, 0.11), (0.56, 0.06, 0.1), (0.72, 0.1, 0.085), (0.85, 0.17, 0.07)]
    for tx, ty, tr in toes:                      # big toe on the inside of each foot
        cx = tx if not left else 1 - tx
        pygame.draw.circle(surf, colour, (int(cx * w), int(ty * length + tr * length)), int(tr * length))
    return surf


class Footprint:
    def __init__(self, image, x, y, born):
        self.image, self.x, self.y, self.born = image, x, y, born


class FootprintGame:
    def __init__(self, w, h):
        self.w, self.h = w, h
        length = int(h * PRINT_LEN)
        self.shapes = {(c, left): make_print(length, c, left) for c in STEAMOJI for left in (False, True)}
        self.badge = load_badge(int(h * 0.4), alpha=70)     # faint watermark under the prints
        self.reset()

    def reset(self):
        self.prints = []
        self.walkers = {}          # foot id -> (last stamp x, y, heading, next side, colour)
        self.colour_turn = 0

    def stamp(self, x, y, heading, left, colour, now):
        side = (-1 if left else 1) * STEP_SIDE * self.h * PRINT_LEN * 0.46
        px = x + math.cos(heading + math.pi / 2) * side            # step to one side of the path
        py = y + math.sin(heading + math.pi / 2) * side
        angle = -math.degrees(heading) - 90                        # image points up; turn it to the heading
        img = pygame.transform.rotate(self.shapes[(colour, left)], angle)
        self.prints.append(Footprint(img, px, py, now))

    def update(self, dt, feet, now):
        self.now = now
        stride = STRIDE * self.h
        for f in feet:
            if f.id not in self.walkers:
                colour = STEAMOJI[self.colour_turn % len(STEAMOJI)]
                self.colour_turn += 1
                heading = math.atan2(f.vy, f.vx) if f.speed > 30 else -math.pi / 2   # default: facing up
                self.stamp(f.x, f.y, heading, False, colour, now)
                self.walkers[f.id] = [f.x, f.y, heading, True, colour]
                continue
            wx, wy, heading, left, colour = self.walkers[f.id]
            d = math.hypot(f.x - wx, f.y - wy)
            if d >= stride:
                heading = math.atan2(f.y - wy, f.x - wx)           # direction actually walked
                self.stamp(f.x, f.y, heading, left, colour, now)
                self.walkers[f.id] = [f.x, f.y, heading, not left, colour]
        live = {f.id for f in feet}
        self.walkers = {k: v for k, v in self.walkers.items() if k in live}
        self.prints = [p for p in self.prints if now - p.born < FADE_SECONDS][-MAX_PRINTS:]

    def draw(self, surf):
        surf.fill(BACKGROUND)
        if self.badge:
            surf.blit(self.badge, self.badge.get_rect(center=(self.w // 2, self.h // 2)))
        for p in self.prints:
            age = (self.now - p.born) / FADE_SECONDS
            alpha = int(255 * (1 - age) ** 1.5)
            p.image.set_alpha(alpha)
            surf.blit(p.image, p.image.get_rect(center=(int(p.x), int(p.y))))
        if not self.prints:
            draw_text(surf, "Walk across the floor!", 56, (90, 95, 150), (self.w // 2, int(self.h * 0.82)))


if __name__ == "__main__":
    run_game(FootprintGame, "Footprints")
