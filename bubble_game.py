#!/usr/bin/env python3
"""
Stomp the Steamoji bubbles. Bubbles in Steamoji colours drift around; stomp one to pop it.

Logo: save the Steamoji logo as steamoji_logo.png in this folder and it appears in every
bubble. Without it, the bubbles say "steamoji".

Run:  py bubble_game.py --display 1        (needs lidar_bridge.py running)
Keys: C targets, D feet, R restart, Esc quit. Mouse click = stomp.
"""

import math
import random

import pygame

from floor_common import BACKGROUND, STEAMOJI, WHITE, draw_text, load_logo, run_game

NUM_BUBBLES = 7
STOMP_REACH = 30          # px added to the bubble radius when checking for a stomp
SPAWN_SAFE = 0.5          # new bubbles can't be popped for this long
WHITE_DISC = False        # True = blue logo on a white disc; False = white logo straight on the bubble


class Bubble:
    def __init__(self, w, h, now):
        self.r = random.randint(int(h * 0.07), int(h * 0.11))
        self.x = random.uniform(self.r, w - self.r)
        self.y = random.uniform(self.r + 60, h - self.r)
        speed = random.uniform(40, 90)
        a = random.uniform(0, 2 * math.pi)
        self.vx, self.vy = speed * math.cos(a), speed * math.sin(a)
        self.colour = random.choice(STEAMOJI)
        self.born = now
        self.wobble = random.uniform(0, 6.28)

    def update(self, dt, w, h):
        self.x += self.vx * dt
        self.y += self.vy * dt
        if not self.r <= self.x <= w - self.r:
            self.vx = -self.vx
            self.x = max(self.r, min(w - self.r, self.x))
        if not self.r + 50 <= self.y <= h - self.r:
            self.vy = -self.vy
            self.y = max(self.r + 50, min(h - self.r, self.y))
        self.wobble += dt * 2


class Spark:
    def __init__(self, x, y, colour):
        a = random.uniform(0, 2 * math.pi)
        s = random.uniform(150, 500)
        self.x, self.y = x, y
        self.vx, self.vy = s * math.cos(a), s * math.sin(a)
        self.colour = colour
        self.life = random.uniform(0.4, 0.9)

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.92
        self.vy *= 0.92
        self.life -= dt


class BubbleGame:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.logo_cache = {}
        self.has_logo = load_logo(10) is not None
        if not self.has_logo:
            print("No steamoji_logo.png found - bubbles will say 'steamoji' instead.")
        self.reset()

    def reset(self):
        self.bubbles, self.sparks, self.score = [], [], 0

    def logo(self, size):
        size = max(8, size // 4 * 4)                 # cache a few sizes only
        if size not in self.logo_cache:
            img = load_logo(size)
            if img is not None and not WHITE_DISC:
                img.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)   # recolour to white, keep transparency
            self.logo_cache[size] = img
        return self.logo_cache[size]

    def update(self, dt, feet, now):
        while len(self.bubbles) < NUM_BUBBLES:
            self.bubbles.append(Bubble(self.w, self.h, now))
        for b in self.bubbles[:]:
            if now - b.born < SPAWN_SAFE:
                continue
            if any(math.hypot(f.x - b.x, f.y - b.y) < b.r + STOMP_REACH for f in feet):
                self.bubbles.remove(b)
                self.sparks += [Spark(b.x, b.y, c) for c in [b.colour] * 20 + [WHITE] * 10]
                self.score += 1
        for b in self.bubbles:
            b.update(dt, self.w, self.h)
        for s in self.sparks:
            s.update(dt)
        self.sparks = [s for s in self.sparks if s.life > 0]
        self.now = now

    def draw(self, surf):
        surf.fill(BACKGROUND)
        for b in self.bubbles:
            grow = min(1.0, (self.now - b.born) * 3)
            r = int(b.r * grow * (1 + 0.03 * math.sin(b.wobble)))
            if r < 4:
                continue
            x, y = int(b.x), int(b.y)
            pygame.draw.circle(surf, b.colour, (x, y), r)
            if WHITE_DISC:
                pygame.draw.circle(surf, WHITE, (x, y), int(r * 0.78))
                pygame.draw.circle(surf, b.colour, (x, y), int(r * 0.78), max(2, r // 18))
            else:
                pygame.draw.circle(surf, WHITE, (x, y), r, max(2, r // 14))   # thin white rim
            text_colour = b.colour if WHITE_DISC else WHITE
            if self.has_logo:
                img = self.logo(int(r * 1.55))
                surf.blit(img, img.get_rect(center=(x, y + r * 0.05)))
            else:
                draw_text(surf, "steamoji", max(12, int(r * 0.3)), text_colour, (x, y))
            pygame.draw.circle(surf, WHITE, (int(x - r * 0.55), int(y - r * 0.55)), max(3, r // 9))  # shine
        for s in self.sparks:
            pygame.draw.circle(surf, s.colour, (int(s.x), int(s.y)), max(1, int(7 * s.life)))
        draw_text(surf, f"Score: {self.score}", 48, WHITE, (self.w // 2, 36))


if __name__ == "__main__":
    run_game(BubbleGame, "Stomp the Steamoji bubbles")
