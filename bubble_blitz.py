#!/usr/bin/env python3
"""
Bubble Blitz - pop as many Steamoji bubbles as you can in 15 seconds.

Flow:  stand in the START circle -> 3-2-1 -> 15 s of bubbles -> your score (5 s) -> START again.

Run:  py bubble_blitz.py --display 1        (needs lidar_bridge.py running)
Keys: Space = start, R = back to the start screen, C targets, D feet, Esc quit.
      Mouse drag = a foot.
"""

import math
import random
import time

import pygame

from bubble_game import Bubble, BubbleGame, Spark
from floor_common import BLUE, RED, STEAMOJI, WHITE, YELLOW, draw_text, run_game

GAME_SECONDS = 15
NUM_BUBBLES = 18            # the normal game has 7
BUBBLE_R = (0.055, 0.085)   # radius range, fraction of screen height (a bit smaller to fit them all)
COUNTDOWN = 3
START_DWELL = 0.6           # seconds standing in the START circle to begin
RESULT_SECONDS = 5


class BubbleBlitz(BubbleGame):
    def __init__(self, w, h):
        self.best = 0                             # best score since the game was started
        super().__init__(w, h)                    # sets up the logo, calls reset()

    def reset(self):
        self.bubbles, self.sparks, self.score = [], [], 0
        self.now = time.time()
        self.state, self.t0, self.dwell = "ready", self.now, 0.0

    def go(self, state):
        self.state, self.t0 = state, self.now

    def on_key(self, key):
        if key == pygame.K_SPACE and self.state == "ready":
            self.go("countdown")

    def start_circle(self):
        return self.w / 2, self.h * 0.6, self.h * 0.17

    # ------------------------------------------------------------ update
    def update(self, dt, feet, now):
        self.now = now
        t = now - self.t0
        for s in self.sparks:
            s.update(dt)
        self.sparks = [s for s in self.sparks if s.life > 0]

        if self.state == "ready":
            cx, cy, r = self.start_circle()
            inside = any(math.hypot(f.x - cx, f.y - cy) < r for f in feet)
            self.dwell = self.dwell + dt if inside else 0.0
            if self.dwell >= START_DWELL:
                self.go("countdown")

        elif self.state == "countdown":
            if t >= COUNTDOWN:
                self.bubbles, self.score = [], 0
                self.go("play")

        elif self.state == "play":
            while len(self.bubbles) < NUM_BUBBLES:
                b = Bubble(self.w, self.h, now)
                b.r = random.randint(int(self.h * BUBBLE_R[0]), int(self.h * BUBBLE_R[1]))
                b.x = random.uniform(b.r, self.w - b.r)
                b.y = random.uniform(b.r + 60, self.h - b.r)
                self.bubbles.append(b)
            for b in self.bubbles[:]:
                if now - b.born < 0.5:
                    continue
                if any(math.hypot(f.x - b.x, f.y - b.y) < b.r + 30 for f in feet):
                    self.bubbles.remove(b)
                    self.sparks += [Spark(b.x, b.y, c) for c in [b.colour] * 14 + [WHITE] * 6]
                    self.score += 1
            for b in self.bubbles:
                b.update(dt, self.w, self.h)
            if t >= GAME_SECONDS:
                for b in self.bubbles:
                    self.sparks += [Spark(b.x, b.y, b.colour) for _ in range(4)]
                self.bubbles = []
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
        w, h, t = self.w, self.h, self.now - self.t0
        big, mid, small = int(h * 0.14), int(h * 0.07), int(h * 0.045)

        if self.state in ("play", "timesup"):
            super().draw(surf)                            # bubbles, sparks, "Score: N"
            left = max(0.0, GAME_SECONDS - t) if self.state == "play" else 0.0
            colour = RED if left <= 5 else YELLOW
            pygame.draw.rect(surf, (40, 44, 80), (0, h - 18, w, 18))
            pygame.draw.rect(surf, colour, (0, h - 18, int(w * left / GAME_SECONDS), 18))
            draw_text(surf, f"{math.ceil(left)}", mid, colour, (w - int(h * 0.08), int(h * 0.06)))
            if self.state == "timesup":
                draw_text(surf, "TIME'S UP!", big, YELLOW, (w // 2, h // 2))
            return

        surf.fill((8, 10, 28))
        for s in self.sparks:
            pygame.draw.circle(surf, s.colour, (int(s.x), int(s.y)), max(1, int(7 * s.life)))

        if self.state == "ready":
            draw_text(surf, "BUBBLE BLITZ", big, YELLOW, (w // 2, int(h * 0.13)))
            draw_text(surf, f"Pop as many as you can in {GAME_SECONDS} seconds!", small, WHITE,
                      (w // 2, int(h * 0.26)))
            cx, cy, r = self.start_circle()
            pulse = 1 + 0.05 * math.sin(self.now * 4)
            pygame.draw.circle(surf, BLUE, (int(cx), int(cy)), int(r * pulse))
            pygame.draw.circle(surf, WHITE, (int(cx), int(cy)), int(r * pulse), 6)
            if self.dwell > 0:                            # yellow ring fills while you stand there
                ang = 2 * math.pi * min(1, self.dwell / START_DWELL)
                pygame.draw.arc(surf, YELLOW, (cx - r - 14, cy - r - 14, 2 * r + 28, 2 * r + 28),
                                math.pi / 2 - ang, math.pi / 2, 12)
            draw_text(surf, "STAND HERE", int(h * 0.036), WHITE, (int(cx), int(cy - h * 0.02)))
            draw_text(surf, "TO START", int(h * 0.036), WHITE, (int(cx), int(cy + h * 0.035)))
            if self.best:
                draw_text(surf, f"Best today: {self.best}", small, (150, 160, 220), (w // 2, int(h * 0.9)))

        elif self.state == "countdown":
            n = COUNTDOWN - int(t)
            grow = 1 + 0.6 * (t % 1)
            draw_text(surf, str(n), int(big * 1.6 * grow), STEAMOJI[n % len(STEAMOJI)], (w // 2, h // 2))
            draw_text(surf, "Get ready!", mid, WHITE, (w // 2, int(h * 0.84)))

        elif self.state == "result":
            draw_text(surf, "You popped", mid, WHITE, (w // 2, int(h * 0.22)))
            draw_text(surf, str(self.score), int(big * 1.8), YELLOW, (w // 2, int(h * 0.46)))
            draw_text(surf, "bubbles!", mid, WHITE, (w // 2, int(h * 0.68)))
            if self.new_best:
                draw_text(surf, "BEST TODAY!", mid, RED if int(t * 4) % 2 else YELLOW, (w // 2, int(h * 0.85)))
            else:
                draw_text(surf, f"Best today: {self.best}", small, (150, 160, 220), (w // 2, int(h * 0.85)))


if __name__ == "__main__":
    run_game(BubbleBlitz, "Bubble Blitz")
