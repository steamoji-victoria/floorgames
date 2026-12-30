#!/usr/bin/env python3
"""
Chimney Drop - you are Santa above a snowy neighbourhood of 5 x 5 houses. A chimney lights up:
jump onto that house to drop a present down it, then race to the next glowing chimney.
Deliver as many presents as you can in 15 seconds.

Flow:  stand in the START circle -> 3-2-1 -> 15 s of deliveries -> your score -> START again.

VIEW at the top picks the look: "isometric" (3D-looking houses) or "top" (straight down).
In isometric view a house counts wherever it is drawn, and on its yard: jump on the house you see.

Run:  py chimney_drop.py --display 1        (needs lidar_bridge.py running)
Keys: Space = start, R = back to the start screen, C targets, D feet, Esc quit.
      Mouse drag = a foot.
"""

import math
import random

import pygame

from floor_common import BLUE, RED, STEAMOJI, WHITE, YELLOW, draw_text, load_badge, run_game

# ---------------- Settings ----------------
VIEW = "isometric"          # "isometric" (3D-looking town) or "top" (looking straight down)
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


WALLS = [(200, 185, 165), (170, 140, 120), (150, 160, 185), (190, 170, 130), (160, 175, 160)]


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def up(p, dy):
    return (p[0], p[1] - dy)


def convex_hull(points):
    pts = sorted(set((round(x, 1), round(y, 1)) for x, y in points))
    def half(seq):
        out = []
        for p in seq:
            while len(out) >= 2 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                     - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out
    lower, upper = half(pts), half(reversed(pts))
    return lower[:-1] + upper[:-1]


class House:
    def __init__(self, row, col):
        self.row, self.col = row, col
        self.roof = random.choice(ROOFS)
        self.lit_at = None          # time this chimney lit up (None = not lit)
        self.delivered = False
        self.gift_colour = random.choice(STEAMOJI)
        # Filled in by the layout:
        self.chimney_top = (0, 0)   # where smoke and presents come from
        self.gift_spot = (0, 0)     # where a delivered present sits
        self.hit = []               # outline of the house as drawn: a foot inside it counts
        self.shapes = []            # isometric drawing: (colour, points, line width) in order


class ChimneyDrop:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.bar = int(h * 0.1)
        self.houses = [House(r, c) for r in range(GRID) for c in range(GRID)]
        for i, hs in enumerate(self.houses):
            hs.idx = i
        if VIEW == "isometric":
            self.layout_isometric()
        else:
            self.layout_top()
        self.build_hit_map()
        self.badge = load_badge(int(h * 0.075))
        self.dim = pygame.Surface((w, h), pygame.SRCALPHA)
        self.dim.fill((8, 10, 28, 185))
        self.best = 0
        self.now = 0.0
        self.occupied = set()
        self.reset()

    # ------------------------------------------------------------ top-down layout
    def layout_top(self):
        w, h, top = self.w, self.h, self.bar
        cw, ch = (w * 0.94) / GRID, (h * 0.88) / GRID
        gx, gy = cw * 0.14, ch * 0.17                   # street widths
        pad = int(min(gx, gy) / 2)                      # a foot just off the roof still counts
        for hs in self.houses:
            hs.rect = pygame.Rect(int(w * 0.03 + hs.col * cw + gx / 2), int(top + hs.row * ch + gy / 2),
                                  int(cw - gx), int(ch - gy))
            side = random.choice((0.22, 0.72))
            hs.chimney = pygame.Rect(0, 0, int(hs.rect.width * 0.13), int(hs.rect.height * 0.3))
            hs.chimney.center = (hs.rect.left + int(hs.rect.width * (side + 0.06)), hs.rect.top + int(hs.rect.height * 0.27))
            hs.chimney_top = hs.chimney.center
            left_side = hs.chimney.centerx < hs.rect.centerx
            hs.gift_spot = (hs.rect.centerx + (1 if left_side else -1) * hs.rect.width // 5,
                            hs.rect.top + int(hs.rect.height * 0.72))
            r = hs.rect.inflate(pad * 2, pad * 2)
            hs.hit = [r.topleft, r.topright, r.bottomright, r.bottomleft]
        self.draw_order = list(self.houses)
        self.town = self.draw_town_top(top, cw, ch)

    def draw_town_top(self, top, cw, ch):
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

    # ------------------------------------------------------------ isometric layout
    def layout_isometric(self):
        """Diamond tiles, 2:1 isometric. Houses are little 3D boxes with pitched roofs."""
        w, h, top = self.w, self.h, self.bar
        tw = min(w * 0.18, (h - top - h * 0.02) / 2.88)     # tile width; the town fits under the score bar
        th = tw / 2
        self.tile_w = tw
        ox, oy = w / 2, top + tw * 0.38 + th / 2
        town = pygame.Surface((w, h))
        town.fill(STREET)
        rng = random.Random(7)
        for _ in range(160):                                # snow speckles on the streets
            pygame.draw.circle(town, (40, 46, 80), (rng.randrange(w), rng.randrange(top, h)), rng.randint(1, 3))
        for hs in self.houses:
            cx, cy = ox + (hs.col - hs.row) * tw / 2, oy + (hs.col + hs.row) * th / 2
            hs.centre = (cx, cy)
            yard = [(cx - tw * 0.47, cy), (cx, cy - th * 0.47), (cx + tw * 0.47, cy), (cx, cy + th * 0.47)]
            hs.tile = [(cx - tw / 2, cy), (cx, cy - th / 2), (cx + tw / 2, cy), (cx, cy + th / 2)]   # the yard counts too
            pygame.draw.polygon(town, YARD, yard)
            pygame.draw.polygon(town, (60, 70, 120), yard, 2)
            self.build_iso_house(hs, cx, cy, tw, th, rng)
        pygame.draw.rect(town, (8, 10, 28), (0, 0, w, top))
        self.town = town
        self.draw_order = sorted(self.houses, key=lambda hs: (hs.col + hs.row, hs.col))   # back to front

    def build_iso_house(self, hs, cx, cy, tw, th, rng):
        k = 0.54                                            # house footprint, fraction of the tile
        L, B, R, T = (cx - k * tw / 2, cy), (cx, cy + k * th / 2), (cx + k * tw / 2, cy), (cx, cy - k * th / 2)
        wall_h, roof_h = tw * rng.uniform(0.12, 0.16), tw * 0.13
        Lu, Bu, Ru, Tu = (up(p, wall_h) for p in (L, B, R, T))
        wall = rng.choice(WALLS)
        roof = hs.roof
        shapes = []
        # a snowy tree beside the house
        tx = cx + (-1 if rng.random() < 0.5 else 1) * tw * 0.39
        tree = [(tx, cy - tw * 0.22), (tx - tw * 0.05, cy + th * 0.05), (tx + tw * 0.05, cy + th * 0.05)]
        shapes += [((30, 90, 60), tree, 0), (SNOW, [tree[0], lerp(tree[0], tree[1], 0.3), lerp(tree[0], tree[2], 0.3)], 0)]
        # walls: left in shadow, right in light
        shapes += [(shade(wall, 0.62), [L, B, Bu, Lu], 0), (shade(wall, 0.9), [B, R, Ru, Bu], 0)]

        def on_wall(p0, p1, u, v):                          # a point on a wall: u along it, v up it
            q = lerp(p0, p1, u)
            return (q[0], q[1] - wall_h * v)

        for u in (0.25, 0.62):                              # windows, warm light inside
            shapes.append(((255, 205, 110), [on_wall(L, B, u, 0.35), on_wall(L, B, u + 0.16, 0.35),
                                              on_wall(L, B, u + 0.16, 0.7), on_wall(L, B, u, 0.7)], 0))
        shapes.append(((70, 40, 30), [on_wall(B, R, 0.42, 0), on_wall(B, R, 0.58, 0),
                                      on_wall(B, R, 0.58, 0.62), on_wall(B, R, 0.42, 0.62)], 0))   # door
        # pitched roof: the ridge runs one of two ways
        if rng.random() < 0.5:
            ra, rb = up(lerp(Lu, Tu, 0.5), roof_h), up(lerp(Bu, Ru, 0.5), roof_h)
            front, back, gable = [Lu, Bu, rb, ra], [Tu, Ru, rb, ra], [Bu, Ru, rb]
            gable_colour = shade(wall, 0.9)
        else:
            ra, rb = up(lerp(Lu, Bu, 0.5), roof_h), up(lerp(Tu, Ru, 0.5), roof_h)
            front, back, gable = [Bu, Ru, rb, ra], [Lu, Tu, rb, ra], [Lu, Bu, ra]
            gable_colour = shade(wall, 0.62)
        shapes += [(gable_colour, gable, 0), (shade(roof, 0.65), back, 0), (roof, front, 0)]
        shapes += [(SNOW, [ra, rb], max(3, int(tw * 0.02))), (SNOW, [front[0], front[1]], max(2, int(tw * 0.012)))]
        # chimney on the front slope, near the ridge
        base = lerp(lerp(ra, rb, 0.3), lerp(front[0], front[1], 0.3), 0.3)
        cw, ch = tw * 0.05, tw * 0.12
        cL, cB, cR, cT = (base[0] - cw, base[1]), (base[0], base[1] + cw / 2), (base[0] + cw, base[1]), (base[0], base[1] - cw / 2)
        cLu, cBu, cRu, cTu = (up(p, ch) for p in (cL, cB, cR, cT))
        brick = (150, 65, 50)
        shapes += [(shade(brick, 0.65), [cL, cB, cBu, cLu], 0), (brick, [cB, cR, cRu, cBu], 0),
                   (shade(brick, 1.15), [cLu, cBu, cRu, cTu], 0)]
        hs.chimney_box = [cLu, cBu, cRu, cTu]
        hs.chimney_top = lerp(cLu, cRu, 0.5)
        hs.gift_spot = lerp(lerp(ra, rb, 0.75), lerp(front[0], front[1], 0.75), 0.45)
        hs.shapes = shapes
        hs.outline = convex_hull([L, B, R, Lu, Tu, Ru, Bu, ra, rb, cLu, cTu, cRu])
        mx = sum(p[0] for p in hs.outline) / len(hs.outline)
        my = sum(p[1] for p in hs.outline) / len(hs.outline)
        hs.hit = [(mx + (x - mx) * 1.08, my + (y - my) * 1.08) for x, y in hs.outline]   # a little extra all round

    # ------------------------------------------------------------ which house is under a foot
    def build_hit_map(self):
        """Paint every house's outline in its own colour, back to front, so where houses
        overlap the one in front wins - exactly as they look."""
        self.hit_map = pygame.Surface((self.w, self.h))
        self.hit_map.fill((0, 0, 0))
        for hs in self.draw_order:
            if getattr(hs, "tile", None):
                pygame.draw.polygon(self.hit_map, (hs.idx + 1, 0, 0), hs.tile)
            pygame.draw.polygon(self.hit_map, (hs.idx + 1, 0, 0), hs.hit)

    def houses_under(self, feet):
        found, r = set(), self.h * 0.012
        for f in feet:
            for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)):
                x, y = int(f.x + dx), int(f.y + dy)
                if 0 <= x < self.w and 0 <= y < self.h:
                    k = self.hit_map.get_at((x, y))[0]
                    if k:
                        found.add(k - 1)
        return found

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
        return hs.idx in self.occupied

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
        self.occupied = self.houses_under(feet)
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
                    cx, cy = hs.chimney_top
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
    def draw_waiting(self, surf, hs, now):
        """Smoke and a bobbing present over a glowing chimney (drawn on top of everything)."""
        h = self.h
        cx, cy = hs.chimney_top
        age = now - hs.lit_at
        for k in range(3):                                         # smoke puffs rising
            a = (age * 0.8 + k / 3) % 1
            pygame.draw.circle(surf, (200, 205, 225), (int(cx + math.sin(a * 6 + k) * 8), int(cy - a * h * 0.08)),
                               int(h * 0.012 + a * h * 0.02), 3)
        bob = math.sin(age * 4) * h * 0.012
        draw_present(surf, int(cx), int(cy - h * 0.06 + bob), int(h * 0.06), hs.gift_colour)

    def draw_houses_top(self, surf, now):
        for hs in self.houses:
            if hs.delivered:
                draw_present(surf, *hs.gift_spot, int(hs.rect.height * 0.32), hs.gift_colour)
            if hs.lit_at is not None:
                pulse = 0.5 + 0.5 * math.sin((now - hs.lit_at) * 5)    # smooth glow, no flashing
                glow = hs.rect.inflate(int(14 + 10 * pulse), int(14 + 10 * pulse))
                pygame.draw.rect(surf, YELLOW, glow, 8, border_radius=10)
                pygame.draw.rect(surf, (255, 150, 40), hs.chimney.inflate(-hs.chimney.width // 2, -hs.chimney.height // 2))
                self.draw_waiting(surf, hs, now)

    def draw_houses_iso(self, surf, now):
        tw = self.tile_w
        for hs in self.draw_order:                                 # back to front, so nearer houses overlap
            for colour, pts, width in hs.shapes:
                if width:
                    pygame.draw.lines(surf, colour, False, pts, width)
                else:
                    pygame.draw.polygon(surf, colour, pts)
            hole = [lerp(hs.chimney_top, p, 0.55) for p in hs.chimney_box]
            if hs.lit_at is not None:
                pulse = 0.5 + 0.5 * math.sin((now - hs.lit_at) * 5)    # smooth glow, no flashing
                pygame.draw.polygon(surf, YELLOW, hs.outline, int(5 + 4 * pulse))
                pygame.draw.polygon(surf, (255, 150, 40), hole)
            else:
                pygame.draw.polygon(surf, (25, 15, 15), hole)
            if hs.delivered:
                draw_present(surf, int(hs.gift_spot[0]), int(hs.gift_spot[1]), int(tw * 0.11), hs.gift_colour)
        for hs in self.houses:
            if hs.lit_at is not None:
                self.draw_waiting(surf, hs, now)

    def draw(self, surf):
        w, h, now = self.w, self.h, self.now
        t = now - self.t0
        big, mid, small = int(h * 0.13), int(h * 0.065), int(h * 0.042)
        surf.blit(self.town, (0, 0))
        if VIEW == "isometric":
            self.draw_houses_iso(surf, now)
        else:
            self.draw_houses_top(surf, now)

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
