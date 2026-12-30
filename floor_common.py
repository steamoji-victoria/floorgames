#!/usr/bin/env python3
"""
Shared code for the LiDAR floor games: screen setup, foot tracking, Steamoji colours,
calibration targets, and the main loop.

Each game is a class with reset(), update(dt, feet, now) and draw(surface), and is
started with run_game(GameClass, "Title"). Keys in every game:
    C = calibration targets   D = show detected feet   R = restart   Esc = quit
Click and drag with the mouse to stand in for a foot when testing without the LiDAR.
"""

import argparse
import json
import math
import socket
import sys
import time
from pathlib import Path

import pygame

UDP_PORT = 5005
TARGETS = [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)]   # must match lidar_bridge.py
HERE = Path(__file__).resolve().parent

# Steamoji brand colours (RGB)
BLUE = (46, 51, 140)
YELLOW = (249, 206, 71)
RED = (203, 55, 50)
ROSE = (225, 121, 150)
ORANGE = (233, 150, 62)
STEAMOJI = [BLUE, YELLOW, RED, ROSE, ORANGE]
WHITE = (255, 255, 255)
BACKGROUND = (8, 10, 28)     # near-black: the projector shows almost no light here

MATCH_DIST = 0.12            # a foot moving less than this (fraction of screen width) between scans is the same foot
FOOT_TIMEOUT = 0.35          # forget a foot after this long unseen
VEL_SMOOTH = 0.5             # 0-1: how quickly a foot's speed estimate follows new readings


class Foot:
    """One tracked foot. x, y in pixels; vx, vy in pixels per second."""
    _next_id = 0

    def __init__(self, x, y, now):
        self.id = Foot._next_id
        Foot._next_id += 1
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.born = self.seen = now
        self.is_new = True        # True only on the frame it first appears (a "stomp")
        self.moved = False        # True on frames when a fresh position arrived

    @property
    def speed(self):
        return math.hypot(self.vx, self.vy)

    def move_to(self, x, y, now):
        dt = max(1e-3, now - self.seen)
        self.vx += (( x - self.x) / dt - self.vx) * VEL_SMOOTH
        self.vy += (( y - self.y) / dt - self.vy) * VEL_SMOOTH
        self.x, self.y, self.seen = x, y, now
        self.moved = True


class FootTracker:
    """Matches each LiDAR scan's feet to the feet already being tracked."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.feet = []

    def update(self, points, now):
        for f in self.feet:
            f.is_new = f.moved = False
        if points is not None:
            unmatched = list(self.feet)
            for x, y in points:
                best = min(unmatched, key=lambda f: math.hypot(f.x - x, f.y - y), default=None)
                if best and math.hypot(best.x - x, best.y - y) < MATCH_DIST * self.w:
                    best.move_to(x, y, now)
                    unmatched.remove(best)
                else:
                    self.feet.append(Foot(x, y, now))
        self.feet = [f for f in self.feet if now - f.seen <= FOOT_TIMEOUT]
        return self.feet


def load_logo(size):
    """Steamoji logo from steamoji_logo.png next to the games, scaled to fit size x size."""
    path = HERE / "steamoji_logo.png"
    if not path.exists():
        return None
    img = pygame.image.load(str(path)).convert_alpha()
    scale = size / max(img.get_width(), img.get_height())
    return pygame.transform.smoothscale(img, (max(1, int(img.get_width() * scale)),
                                              max(1, int(img.get_height() * scale))))


BADGE_FILE = "steamoji_victoria_round.png"   # round Steamoji Victoria logo, next to the games


def load_badge(size, alpha=255):
    """Round Steamoji Victoria logo scaled to fit size x size (None if the file is missing)."""
    path = HERE / BADGE_FILE
    if not path.exists():
        print(f"(No {BADGE_FILE} found next to the games - playing without the round logo.)")
        return None
    img = pygame.image.load(str(path)).convert_alpha()
    scale = size / max(img.get_width(), img.get_height())
    img = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * scale)),
                                             max(1, int(img.get_height() * scale))))
    if alpha < 255:
        img.set_alpha(alpha)
    return img


def draw_text(surf, text, size, colour, center, font_cache={}):
    key = size
    if key not in font_cache:
        font_cache[key] = pygame.font.SysFont("arial", size, bold=True)
    img = font_cache[key].render(text, True, colour)
    surf.blit(img, img.get_rect(center=center))


def run_game(game_class, title):
    p = argparse.ArgumentParser(description=title)
    p.add_argument("--display", type=int, default=0, help="screen number (projector is usually 1)")
    p.add_argument("--windowed", action="store_true", help="run in a 1280x720 window")
    p.add_argument("--targets", action="store_true", help="start with the calibration targets showing")
    args = p.parse_args()

    pygame.init()
    sizes = pygame.display.get_desktop_sizes()
    print("Displays found:", ", ".join(f"{i} = {w}x{h}" for i, (w, h) in enumerate(sizes)))
    if args.display >= len(sizes):
        print(f"Display {args.display} not found - using display 0. "
              "Projector connected? Press Win+P and choose 'Extend'.")
        args.display = 0
    if args.windowed:
        screen = pygame.display.set_mode((1280, 720))
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN, display=args.display)
    pygame.display.set_caption(title)
    w, h = screen.get_size()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(("127.0.0.1", UDP_PORT))
    except OSError:
        sys.exit("Port 5005 is busy: another game (or lidar_mouse.py) is already running. Close it first.")
    sock.setblocking(False)

    tracker = FootTracker(w, h)
    game = game_class(w, h)
    clock = pygame.time.Clock()
    show_targets, show_feet = args.targets, False
    mouse_foot = None

    running = True
    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        now = time.time()

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False
            elif e.type == pygame.KEYDOWN and getattr(game, "typing", False) and hasattr(game, "on_type"):
                game.on_type(e)                     # the game wants every key, Esc too (e.g. a text tool)
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
                running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_c:
                    show_targets = not show_targets
                elif e.key == pygame.K_d:
                    show_feet = not show_feet
                elif e.key == pygame.K_r:
                    game.reset()
                elif hasattr(game, "on_key"):
                    game.on_key(e.key)

        # Newest LiDAR scan (only the latest matters).
        points = None
        while True:
            try:
                data, _ = sock.recvfrom(65536)
            except BlockingIOError:
                break
            points = [(u * w, v * h) for u, v in json.loads(data)["feet"]]
        if points is not None and hasattr(game, "on_scan"):
            game.on_scan(points, now)       # raw feet from each new LiDAR scan, for games that need it fast
        feet = list(tracker.update(points, now))

        # Mouse stands in for a foot while the button is held.
        if pygame.mouse.get_pressed()[0]:
            mx, my = pygame.mouse.get_pos()
            if mouse_foot is None:
                mouse_foot = Foot(mx, my, now)
            else:
                mouse_foot.is_new = False
                mouse_foot.move_to(mx, my, now)
            feet.append(mouse_foot)
        else:
            mouse_foot = None

        game.update(dt, feet, now)
        game.draw(screen)

        if show_feet:
            for f in feet:
                pygame.draw.circle(screen, (0, 255, 255), (int(f.x), int(f.y)), 25, 3)
                pygame.draw.line(screen, (0, 255, 255), (f.x, f.y), (f.x + f.vx * 0.2, f.y + f.vy * 0.2), 3)
        if show_targets:
            for i, (u, v) in enumerate(TARGETS):
                x, y = int(u * w), int(v * h)
                pygame.draw.circle(screen, (255, 255, 0), (x, y), 30, 3)
                pygame.draw.line(screen, (255, 255, 0), (x - 45, y), (x + 45, y), 3)
                pygame.draw.line(screen, (255, 255, 0), (x, y - 45), (x, y + 45), 3)
                draw_text(screen, str(i + 1), 32, (255, 255, 0), (x + 50, y + 40))

        pygame.display.flip()

    pygame.quit()
