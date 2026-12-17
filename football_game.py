#!/usr/bin/env python3
"""
Floor football: kick the balls into the nets at either end. Left team scores in the
right net, right team scores in the left net.

Run:  py football_game.py --display 1      (needs lidar_bridge.py running)
Keys: C targets, D feet, R reset scores, Esc quit. Mouse drag = a foot.
"""

import math
import random

import pygame

from floor_common import BLUE, ORANGE, WHITE, YELLOW, draw_text, load_badge, run_game

NUM_BALLS = 2
FOOT_R = 45               # how big a foot is for kicking (px)
MIN_KICK = 450            # px/s: even a foot standing still gives the ball this push
KICK_BOOST = 1.4          # ball speed = foot speed x this (when faster than MIN_KICK)
MAX_SPEED = 1600
FRICTION = 0.6            # fraction of speed lost per second
GOAL_PAUSE = 1.5          # seconds of celebration before the ball comes back

PITCH = (20, 70, 35)
LINES = (210, 235, 210)


class Ball:
    def __init__(self, x, y, r):
        self.x, self.y, self.r = x, y, r
        self.vx = self.vy = 0.0
        self.spin = 0.0
        self.hidden_until = 0.0
        self.last_kick = {}

    def place(self, x, y, now, delay=0.0):
        self.x, self.y = x, y
        self.vx = random.uniform(-60, 60)
        self.vy = random.uniform(-60, 60)
        self.hidden_until = now + delay


class FootballGame:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.goal_w = int(w * 0.06)                 # net depth
        self.goal_h = int(h * 0.36)                 # mouth height
        self.ball_r = int(h * 0.035)
        self.badge = load_badge(int(h * 0.27), alpha=230)   # sits in the centre circle
        self.reset()

    def reset(self):
        self.score = [0, 0]                         # left team, right team
        self.flash = None                           # (text, colour, until)
        self.balls = []
        for i in range(NUM_BALLS):
            b = Ball(self.w / 2, self.h * (i + 1) / (NUM_BALLS + 1), self.ball_r)
            self.balls.append(b)

    def in_mouth(self, y):
        return abs(y - self.h / 2) < self.goal_h / 2

    def update(self, dt, feet, now):
        self.now = now
        left_line, right_line = self.goal_w, self.w - self.goal_w
        for b in self.balls:
            if now < b.hidden_until:
                continue

            # Kicks: a foot touching the ball pushes it away, harder if the foot is moving.
            for f in feet:
                dx, dy = b.x - f.x, b.y - f.y
                d = math.hypot(dx, dy)
                if d < FOOT_R + b.r and now - b.last_kick.get(f.id, 0) > 0.15:
                    if d < 1:
                        dx, dy, d = random.uniform(-1, 1), random.uniform(-1, 1), 1
                    nx, ny = dx / d, dy / d
                    along = f.vx * nx + f.vy * ny                 # foot speed toward the ball
                    speed = max(MIN_KICK, along * KICK_BOOST, f.speed * 0.8)
                    b.vx = nx * speed + f.vx * 0.3
                    b.vy = ny * speed + f.vy * 0.3
                    b.x, b.y = f.x + nx * (FOOT_R + b.r + 1), f.y + ny * (FOOT_R + b.r + 1)
                    b.last_kick[f.id] = now

            sp = math.hypot(b.vx, b.vy)
            if sp > MAX_SPEED:
                b.vx, b.vy = b.vx / sp * MAX_SPEED, b.vy / sp * MAX_SPEED
            b.x += b.vx * dt
            b.y += b.vy * dt
            slow = max(0.0, 1 - FRICTION * dt)
            b.vx *= slow
            b.vy *= slow
            b.spin += math.hypot(b.vx, b.vy) * dt / b.r

            # Goals: ball fully past a goal line, inside the mouth.
            if b.x < left_line - b.r and self.in_mouth(b.y):
                self.goal(1, b, now)
                continue
            if b.x > right_line + b.r and self.in_mouth(b.y):
                self.goal(0, b, now)
                continue

            # Walls (the goal mouths are open).
            if b.y < b.r:
                b.y, b.vy = b.r, abs(b.vy)
            if b.y > self.h - b.r:
                b.y, b.vy = self.h - b.r, -abs(b.vy)
            if b.x < left_line + b.r and not self.in_mouth(b.y):
                b.x, b.vx = left_line + b.r, abs(b.vx)
            if b.x > right_line - b.r and not self.in_mouth(b.y):
                b.x, b.vx = right_line - b.r, -abs(b.vx)
            b.x = max(b.r, min(self.w - b.r, b.x))           # back of the nets

    def goal(self, team, ball, now):
        self.score[team] += 1
        name, colour = ("LEFT", BLUE) if team == 0 else ("RIGHT", ORANGE)
        self.flash = (f"GOAL!  {name} TEAM", colour, now + GOAL_PAUSE)
        ball.place(self.w / 2, self.h / 2, now, GOAL_PAUSE)

    def draw_net(self, surf, x0, x1):
        top, bot = self.h / 2 - self.goal_h / 2, self.h / 2 + self.goal_h / 2
        rect = pygame.Rect(min(x0, x1), top, abs(x1 - x0), bot - top)
        pygame.draw.rect(surf, (30, 90, 50), rect)
        for gx in range(int(rect.left), int(rect.right), 14):
            pygame.draw.line(surf, (170, 200, 170), (gx, top), (gx, bot), 1)
        for gy in range(int(top), int(bot), 14):
            pygame.draw.line(surf, (170, 200, 170), (rect.left, gy), (rect.right, gy), 1)
        post = x1                                             # goal line side
        pygame.draw.line(surf, WHITE, (post, top), (post, bot), 6)
        pygame.draw.line(surf, WHITE, (x0, top), (x1, top), 6)
        pygame.draw.line(surf, WHITE, (x0, bot), (x1, bot), 6)

    def draw(self, surf):
        w, h = self.w, self.h
        surf.fill(PITCH)
        for i in range(0, w, w // 10):                        # mown stripes
            if (i // (w // 10)) % 2:
                pygame.draw.rect(surf, (24, 78, 40), (i, 0, w // 10, h))
        gl, gr = self.goal_w, w - self.goal_w
        pygame.draw.rect(surf, LINES, (gl, 6, gr - gl, h - 12), 4)
        pygame.draw.line(surf, LINES, (w // 2, 6), (w // 2, h - 6), 4)
        pygame.draw.circle(surf, LINES, (w // 2, h // 2), int(h * 0.15), 4)
        box_h, box_w = self.goal_h * 1.6, w * 0.12
        pygame.draw.rect(surf, LINES, (gl, h / 2 - box_h / 2, box_w, box_h), 4)
        pygame.draw.rect(surf, LINES, (gr - box_w, h / 2 - box_h / 2, box_w, box_h), 4)
        self.draw_net(surf, 0, gl)
        self.draw_net(surf, w, gr)
        if self.badge:
            surf.blit(self.badge, self.badge.get_rect(center=(w // 2, h // 2)))

        for b in self.balls:
            if self.now < b.hidden_until:
                continue
            x, y, r = int(b.x), int(b.y), b.r
            pygame.draw.circle(surf, (0, 0, 0), (x + 4, y + 5), r)            # shadow
            pygame.draw.circle(surf, WHITE, (x, y), r)
            for k in range(5):                                                 # spinning patches
                a = b.spin + k * 2 * math.pi / 5
                pygame.draw.circle(surf, (30, 30, 30),
                                   (int(x + math.cos(a) * r * 0.55), int(y + math.sin(a) * r * 0.55)), r // 4)
            pygame.draw.circle(surf, (30, 30, 30), (x, y), r // 4)
            pygame.draw.circle(surf, (30, 30, 30), (x, y), r, 2)

        draw_text(surf, str(self.score[0]), 64, BLUE, (w * 0.25, 46))
        draw_text(surf, str(self.score[1]), 64, ORANGE, (w * 0.75, 46))
        if self.flash and self.now < self.flash[2]:
            text, colour, _ = self.flash
            pulse = 1 + 0.1 * math.sin(self.now * 12)
            draw_text(surf, text, int(80 * pulse), YELLOW, (w // 2 + 3, h // 2 + 3))
            draw_text(surf, text, int(80 * pulse), colour, (w // 2, h // 2))


if __name__ == "__main__":
    run_game(FootballGame, "Floor football")
