#!/usr/bin/env python3
"""
Brick breaker (Arkanoid style): stand in the glowing zone at the bottom of the floor and
move left and right - the paddle follows your feet. Keep the ball up and smash the bricks.

Run:  py brick_breaker.py --display 1      (needs lidar_bridge.py running)
Keys: C targets, D feet, R restart, Esc quit. Mouse: hold the button and move to steer.
"""

import math
import random

import pygame

from floor_common import BACKGROUND, BLUE, ORANGE, RED, ROSE, STEAMOJI, WHITE, YELLOW, draw_text, load_badge, run_game

ZONE_TOP = 0.62           # feet below this line (fraction of screen height) steer the paddle
PADDLE_W = 0.18           # paddle width (fraction of screen width)
PADDLE_FOLLOW = 10.0      # how quickly the paddle catches up with your feet
BALL_SPEED = 0.55         # starting ball speed (fraction of screen height per second)
SPEED_UP = 1.03           # ball gets this much faster per brick
MAX_SPEED = 1.3
LIVES = 3
ROWS, COLS = 5, 10
ROW_COLOURS = [RED, ORANGE, YELLOW, ROSE, BLUE]


class BrickBreaker:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.pw, self.ph = int(w * PADDLE_W), int(h * 0.03)
        self.py = int(h * 0.92)
        self.br = int(h * 0.018)
        self.badge = load_badge(int(h * 0.22), alpha=90)    # faint, between bricks and the foot zone
        self.reset()

    def reset(self):
        self.lives, self.score, self.level = LIVES, 0, 1
        self.paddle_x = self.w / 2
        self.build_bricks()
        self.serve()
        self.message = ("Stand in the zone and move to steer!", 3.0)
        self.msg_until = None

    def build_bricks(self):
        top, gap = self.h * 0.1, 6
        bw = (self.w * 0.9 - gap * (COLS - 1)) / COLS
        bh = self.h * 0.045
        x0 = self.w * 0.05
        self.bricks = []
        for r in range(ROWS):
            for c in range(COLS):
                rect = pygame.Rect(int(x0 + c * (bw + gap)), int(top + r * (bh + gap)), int(bw), int(bh))
                self.bricks.append([rect, ROW_COLOURS[r % len(ROW_COLOURS)]])

    def serve(self):
        self.ball_x, self.ball_y = self.paddle_x, self.py - self.br - 4
        self.speed = BALL_SPEED * self.h * (1 + 0.1 * (self.level - 1))
        self.vx = self.vy = 0.0
        self.waiting = 1.5                       # ball sits on the paddle briefly, then launches

    def launch(self):
        a = math.radians(random.uniform(-150, -30))
        self.vx, self.vy = math.cos(a) * self.speed, -abs(math.sin(a)) * self.speed

    def update(self, dt, feet, now):
        self.now = now
        if self.msg_until is None and self.message:
            self.msg_until = now + self.message[1]

        # Paddle follows the average position of feet in the zone.
        zone = [f for f in feet if f.y >= self.h * ZONE_TOP]
        if zone:
            target = sum(f.x for f in zone) / len(zone)
            self.paddle_x += (target - self.paddle_x) * min(1.0, PADDLE_FOLLOW * dt)
        self.paddle_x = max(self.pw / 2, min(self.w - self.pw / 2, self.paddle_x))

        if self.lives <= 0:
            if zone and now > self.game_over_at + 3:   # step into the zone to play again
                self.reset()
            return

        if self.waiting > 0:
            self.waiting -= dt
            self.ball_x, self.ball_y = self.paddle_x, self.py - self.br - 4
            if self.waiting <= 0:
                self.launch()
            return

        # Move in small steps so a fast ball can't skip through a brick.
        steps = max(1, int(math.hypot(self.vx, self.vy) * dt / (self.br * 0.8)) + 1)
        for _ in range(steps):
            self.step(dt / steps)
            if self.waiting > 0 or self.lives <= 0:
                break

    def step(self, dt):
        r = self.br
        self.ball_x += self.vx * dt
        self.ball_y += self.vy * dt

        if self.ball_x < r:
            self.ball_x, self.vx = r, abs(self.vx)
        if self.ball_x > self.w - r:
            self.ball_x, self.vx = self.w - r, -abs(self.vx)
        if self.ball_y < r:
            self.ball_y, self.vy = r, abs(self.vy)

        # Paddle: where it hits sets the bounce angle.
        left = self.paddle_x - self.pw / 2
        if (self.vy > 0 and self.py - r <= self.ball_y <= self.py + self.ph
                and left - r <= self.ball_x <= left + self.pw + r):
            hit = (self.ball_x - self.paddle_x) / (self.pw / 2)          # -1 .. 1
            a = math.radians(-90 + max(-1, min(1, hit)) * 60)
            sp = math.hypot(self.vx, self.vy)
            self.vx, self.vy = math.cos(a) * sp, math.sin(a) * sp
            self.ball_y = self.py - r

        # Bricks.
        ball = pygame.Rect(int(self.ball_x - r), int(self.ball_y - r), 2 * r, 2 * r)
        for brick in self.bricks:
            rect = brick[0]
            if rect.colliderect(ball):
                self.bricks.remove(brick)
                self.score += 10
                ox = min(ball.right - rect.left, rect.right - ball.left)
                oy = min(ball.bottom - rect.top, rect.bottom - ball.top)
                if ox < oy:
                    self.vx = -self.vx
                else:
                    self.vy = -self.vy
                sp = math.hypot(self.vx, self.vy)
                new = min(sp * SPEED_UP, MAX_SPEED * self.h)
                self.vx, self.vy = self.vx / sp * new, self.vy / sp * new
                break

        if not self.bricks:
            self.level += 1
            self.build_bricks()
            self.serve()
            self.flash(f"Level {self.level}!", 2.0)
        elif self.ball_y > self.h + r:
            self.lives -= 1
            if self.lives > 0:
                self.serve()
                self.flash("Oops! Try again", 1.5)
            else:
                self.game_over_at = self.now
                self.flash(f"Game over - score {self.score}", 999)

    def flash(self, text, seconds):
        self.message = (text, seconds)
        self.msg_until = self.now + seconds

    def draw(self, surf):
        w, h = self.w, self.h
        surf.fill(BACKGROUND)
        zone = pygame.Surface((w, int(h * (1 - ZONE_TOP))), pygame.SRCALPHA)
        zone.fill((*BLUE, 70))
        surf.blit(zone, (0, int(h * ZONE_TOP)))
        pygame.draw.line(surf, (*BLUE,), (0, int(h * ZONE_TOP)), (w, int(h * ZONE_TOP)), 3)
        showing_msg = self.message and self.msg_until and self.now < self.msg_until
        if self.badge and not showing_msg:                    # hide it while a message is up
            surf.blit(self.badge, self.badge.get_rect(center=(w // 2, int(h * 0.49))))

        for rect, colour in self.bricks:
            pygame.draw.rect(surf, colour, rect, border_radius=6)
            pygame.draw.rect(surf, WHITE, rect, 2, border_radius=6)

        prect = pygame.Rect(int(self.paddle_x - self.pw / 2), self.py, self.pw, self.ph)
        pygame.draw.rect(surf, YELLOW, prect, border_radius=self.ph // 2)
        pygame.draw.circle(surf, WHITE, (int(self.ball_x), int(self.ball_y)), self.br)

        draw_text(surf, f"Score {self.score}", 36, WHITE, (w * 0.15, h * 0.04))
        draw_text(surf, f"Level {self.level}", 36, WHITE, (w * 0.5, h * 0.04))
        draw_text(surf, "Lives " + "♥ " * max(0, self.lives), 36, RED, (w * 0.85, h * 0.04))
        if self.message and self.msg_until and self.now < self.msg_until:
            draw_text(surf, self.message[0], 60, YELLOW, (w // 2, int(h * 0.5)))
            if self.lives <= 0:
                draw_text(surf, "Step into the zone to play again", 40, WHITE, (w // 2, int(h * 0.58)))


if __name__ == "__main__":
    run_game(BrickBreaker, "Brick breaker")
