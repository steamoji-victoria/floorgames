#!/usr/bin/env python3
"""
Floor Paint - paint the floor with your feet, like MS Paint.

Toolbar on the left (step on a button to use it):
    Brush / Circle / Square / Text      the tool
    8 colours                           white works as an eraser
    Size                                step on it to cycle small -> medium -> large
    Undo, Save (stand for a moment)     Save writes a PNG into the paintings folder
    Clear (stand for 1.5 s)
    Logo / HIDE at the top (stand for a moment) hides the toolbar to paint the whole floor;
    a small TOOLS tab stays in the corner to bring it back.

Brush:  walk on the canvas and every foot paints.
Circle / Square:  stand still - a shape appears under you and grows while you stay. Step off to drop it.
Text:  a big keyboard appears - stand on letters to type, then DONE, then stand where the words should go.

Run:  py floor_paint.py --display 1        (needs lidar_bridge.py running)

Laptop keyboard (press H in the app to show this list on the floor):
    B brush   O circle   Q square   T or Enter = type text
    1-8 colours (1 black, 2 white, 3 red, 4 orange, 5 yellow, 6 green, 7 blue, 8 pink)
    [ or -  smaller      ] or =  bigger
    Z undo   S save PNG   Delete or R clear (Z brings it back)
    While typing: Enter = done, Enter again = put it in the middle (or click / stand where
    it goes), Backspace edits, Esc stops typing. Ctrl+Z and Ctrl+S work while typing.
    Tab hide / show the toolbar   H help   D show feet   C calibration targets   Esc quit
Mouse: drag = a foot; click the toolbar like a foot; a click places finished text.
"""

import time
from pathlib import Path

import pygame

from floor_common import BLUE, ORANGE, RED, ROSE, WHITE, YELLOW, draw_text, load_badge, run_game

# ---------------- Settings ----------------
SIDEBAR = 0.10              # toolbar width, fraction of the screen
CANVAS_COLOUR = (255, 255, 255)
COLOURS = [(20, 20, 20), WHITE, RED, ORANGE, YELLOW, (60, 170, 80), BLUE, ROSE]
SIZES = ["S", "M", "L"]
BRUSH_R = [0.008, 0.016, 0.03]       # brush radius for S/M/L, fraction of screen height
SHAPE_R = [0.04, 0.07, 0.11]         # starting shape radius
TEXT_PX = [0.06, 0.10, 0.16]         # text height
SHAPE_GROW = 2.5                     # shapes grow to (1 + this) x their start size...
GROW_SECONDS = 2.5                   # ...over this many seconds of standing still
PLANT_TIME = 0.5                     # stand this still this long to start a shape or place text
PLANT_RADIUS = 0.035                 # "still" = within this distance (fraction of screen height)
KEY_DWELL = 0.3                      # stand on a keyboard key this long to type it
UNDO_DEPTH = 12
SAVE_FOLDER = Path(__file__).resolve().parent / "paintings"

PANEL = (24, 28, 62)
BUTTON = (52, 58, 108)
KEY_ROWS = ["ABCDEFGHI", "JKLMNOPQR", "STUVWXYZ!"]
COLOUR_NAMES = ["black", "white", "red", "orange", "yellow", "green", "blue", "pink"]
TOOL_KEYS = {pygame.K_b: "brush", pygame.K_o: "circle", pygame.K_q: "square", pygame.K_t: "text",
             pygame.K_RETURN: "text", pygame.K_KP_ENTER: "text"}
HELP = [
    ("B  O  Q", "brush, circle, square"),
    ("T  or  Enter", "type text"),
    ("1 - 8", "colours: black, white, red, orange, yellow, green, blue, pink"),
    ("[  ]   or   -  =", "smaller / bigger"),
    ("Z", "undo"),
    ("S", "save a PNG"),
    ("Delete  or  R", "clear (Z brings it back)"),
    ("Typing", "Enter = done, Enter again = middle (or click/stand there)"),
    ("", "Backspace edits, Esc stops typing"),
    ("Ctrl+Z  Ctrl+S", "undo / save, even while typing"),
    ("Tab", "hide / show the toolbar"),
    ("H", "show / hide this list"),
    ("D  /  C", "show feet / calibration targets"),
    ("Esc", "quit"),
]


class Button:
    def __init__(self, rect, kind, value=None, dwell=0.0):
        self.rect, self.kind, self.value, self.dwell = pygame.Rect(rect), kind, value, dwell


class FloorPaint:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.sb = int(w * SIDEBAR)
        self.canvas = pygame.Surface((w, h))      # full width: the toolbar sits on top and can be hidden
        self.toolbar = True
        self.font_cache = {}
        self.badge = load_badge(min(self.sb - 16, int(h * 0.085)))
        self.tool, self.colour, self.size = "brush", COLOURS[0], 1
        self.prev_tool = "brush"      # where Esc goes back to from the text tool
        self.show_help = False
        self.undo_stack = []
        self.toast, self.toast_until = "", 0.0
        self.now = time.time()
        self.build_toolbar()
        self.build_keyboard()
        self.standing = {}            # foot id -> [button, since, fired]
        self.last_pt = {}             # foot id -> last canvas point (brush)
        self.anchor = {}              # foot id -> [x, y, since] where it has been standing still
        self.pending = {}             # foot id -> [x, y, born] shape or text growing under a foot
        self.last_paint = 0.0
        self.feet = []
        self.toggle_block = set()     # feet that just used the hide/show button
        self.started = False
        self.reset()
        self.say("Laptop: press H for keyboard shortcuts", 6)

    # ------------------------------------------------------------ layout
    def build_toolbar(self):
        sb, h, pad = self.sb, self.h, max(4, self.sb // 28)
        top = int(h * 0.1)
        rows = 9
        rh = (h - top - pad * (rows + 1)) / rows
        cw = (sb - pad * 3) / 2

        def cell(r, c, span=1):
            return (pad + c * (cw + pad), top + pad + r * (rh + pad), cw * span + pad * (span - 1), rh)

        self.buttons = [Button(cell(0, 0), "tool", "brush"), Button(cell(0, 1), "tool", "circle"),
                        Button(cell(1, 0), "tool", "square"), Button(cell(1, 1), "tool", "text")]
        for i, c in enumerate(COLOURS):
            self.buttons.append(Button(cell(2 + i // 2, i % 2), "colour", c))
        self.buttons.append(Button((pad, pad, sb - 2 * pad, top - pad), "toggle", dwell=0.6))   # hide the toolbar
        tab = int(h * 0.11)
        self.show_tab = Button((pad, pad, tab, tab), "toggle", dwell=0.6)                       # bring it back
        self.buttons += [Button(cell(6, 0, 2), "size"),
                         Button(cell(7, 0), "undo", dwell=0.4), Button(cell(7, 1), "save", dwell=0.8),
                         Button(cell(8, 0, 2), "clear", dwell=1.5)]

    def build_keyboard(self):
        x0, x1 = self.sb + 12, self.w - 12
        y0, y1 = int(self.h * 0.42), self.h - 12
        rows = KEY_ROWS + ["_<>"]                     # bottom row: space, backspace, done
        gap = 10
        kh = (y1 - y0 - gap * (len(rows) - 1)) / len(rows)
        self.keys = []
        for r, row in enumerate(rows[:3]):
            kw = (x1 - x0 - gap * (len(row) - 1)) / len(row)
            for c, ch in enumerate(row):
                self.keys.append(Button((x0 + c * (kw + gap), y0 + r * (kh + gap), kw, kh), "key", ch, dwell=KEY_DWELL))
        y = y0 + 3 * (kh + gap)
        quarter = (x1 - x0 - gap * 2) / 4
        self.keys += [Button((x0, y, quarter * 2, kh), "key", " ", dwell=KEY_DWELL),
                      Button((x0 + quarter * 2 + gap, y, quarter, kh), "key", "BACK", dwell=KEY_DWELL),
                      Button((x0 + quarter * 3 + gap * 2, y, quarter, kh), "key", "DONE", dwell=KEY_DWELL + 0.2)]
        self.keyboard_rect = pygame.Rect(x0 - 12, int(self.h * 0.27), x1 - x0 + 24, self.h - int(self.h * 0.27))

    def font(self, px):
        if px not in self.font_cache:
            self.font_cache[px] = pygame.font.SysFont("arial", px, bold=True)
        return self.font_cache[px]

    # ------------------------------------------------------------ actions
    def reset(self):
        """Clear the picture (R key or the CLEAR button). Undo brings it back."""
        if self.started:
            self.push_undo()
        self.started = True
        self.canvas.fill(CANVAS_COLOUR)
        self.pending.clear()
        self.text, self.text_stage = "", "keys"

    @property
    def typing(self):                 # in the text tool, floor_common sends every key press to on_type
        return self.tool == "text"

    def push_undo(self):
        self.undo_stack.append(self.canvas.copy())
        del self.undo_stack[:-UNDO_DEPTH]

    def undo(self):
        if self.undo_stack:
            self.canvas = self.undo_stack.pop()
            self.say("Undo")
        else:
            self.say("Nothing to undo")

    def save(self):
        SAVE_FOLDER.mkdir(exist_ok=True)
        path = SAVE_FOLDER / time.strftime("painting_%Y-%m-%d_%H-%M-%S.png")
        pygame.image.save(self.canvas, str(path))
        print("Saved", path)
        self.say(f"Saved {path.name}")

    def say(self, text, secs=2.5):
        self.toast, self.toast_until = text, self.now + secs

    def set_tool(self, tool):
        if tool == "text" and self.tool != "text":
            self.prev_tool = self.tool
        self.tool = tool
        self.text, self.text_stage = "", "keys"
        self.pending.clear()

    @property
    def left(self):                   # left edge of the paintable area
        return self.sb if self.toolbar else 0

    def toggle_toolbar(self):
        self.toolbar = not self.toolbar
        self.say("Toolbar on" if self.toolbar else "Toolbar hidden - step on the corner tab (or Tab key) to bring it back", 4)

    def press(self, b):
        if b.kind == "toggle":
            self.toggle_toolbar()
        elif b.kind == "tool":
            self.set_tool(b.value)
        elif b.kind == "colour":
            self.colour = b.value
        elif b.kind == "size":
            self.size = (self.size + 1) % len(SIZES)
        elif b.kind == "undo":
            self.undo()
        elif b.kind == "save":
            self.save()
        elif b.kind == "clear":
            self.reset()
            self.say("Cleared - Undo brings it back")
        elif b.kind == "key":
            self.type_key(b.value)

    def type_key(self, k):
        if k == "BACK":
            self.text = self.text[:-1]
        elif k == "DONE":
            if self.text.strip():
                self.text_stage = "place"
                self.say("Now stand where the words should go", 3)
        elif len(self.text) < 24:
            self.text += k

    def middle(self):
        return self.left + (self.w - self.left) / 2, self.h * 0.35

    def on_type(self, e):
        """Laptop keys while the text tool is on: they type, except for the few below."""
        ctrl = e.mod & pygame.KMOD_CTRL
        if ctrl and e.key == pygame.K_z:
            self.undo()
        elif ctrl and e.key == pygame.K_s:
            self.save()
        elif e.key == pygame.K_TAB:
            self.toggle_toolbar()
        elif e.key == pygame.K_ESCAPE:                     # stop typing, back to the last tool
            self.set_tool(self.prev_tool)
            self.say(self.prev_tool.capitalize())
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.text_stage == "place":
                self.commit(*self.middle(), self.now)      # Enter again: put it in the middle
            else:
                self.type_key("DONE")
        elif e.key == pygame.K_BACKSPACE:
            if self.text_stage == "place":
                self.text_stage = "keys"                   # back to editing
            else:
                self.type_key("BACK")
        elif e.unicode and e.unicode.isprintable() and not ctrl:
            self.text_stage = "keys"
            self.type_key(e.unicode)

    def on_key(self, key):
        """Laptop shortcuts (C, D, R and Esc are handled by floor_common first)."""
        ctrl = pygame.key.get_mods() & pygame.KMOD_CTRL
        number = {pygame.K_1: 0, pygame.K_2: 1, pygame.K_3: 2, pygame.K_4: 3,
                  pygame.K_5: 4, pygame.K_6: 5, pygame.K_7: 6, pygame.K_8: 7,
                  pygame.K_KP1: 0, pygame.K_KP2: 1, pygame.K_KP3: 2, pygame.K_KP4: 3,
                  pygame.K_KP5: 4, pygame.K_KP6: 5, pygame.K_KP7: 6, pygame.K_KP8: 7}
        if key in TOOL_KEYS and not ctrl:
            self.set_tool(TOOL_KEYS[key])
            self.say("Text: type, then Enter" if self.tool == "text" else self.tool.capitalize())
        elif key in number:
            self.colour = COLOURS[number[key]]
            self.say(COLOUR_NAMES[number[key]].capitalize())
        elif key in (pygame.K_LEFTBRACKET, pygame.K_MINUS, pygame.K_KP_MINUS):
            self.size = max(0, self.size - 1)
            self.say("Size " + SIZES[self.size])
        elif key in (pygame.K_RIGHTBRACKET, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self.size = min(len(SIZES) - 1, self.size + 1)
            self.say("Size " + SIZES[self.size])
        elif key == pygame.K_z:
            self.undo()
        elif key == pygame.K_s:
            self.save()
        elif key == pygame.K_DELETE:
            self.reset()
            self.say("Cleared - Z brings it back")
        elif key == pygame.K_TAB:
            self.toggle_toolbar()
        elif key in (pygame.K_h, pygame.K_F1, pygame.K_SLASH):
            self.show_help = not self.show_help

    def shape_r(self, born):
        grow = min(1.0, (self.now - born) / GROW_SECONDS)
        return SHAPE_R[self.size] * self.h * (1 + SHAPE_GROW * grow)

    def commit(self, x, y, born):
        """Drop the shape or text that was growing under a foot onto the canvas."""
        self.push_undo()
        if self.tool == "circle":
            pygame.draw.circle(self.canvas, self.colour, (int(x), int(y)), int(self.shape_r(born)))
        elif self.tool == "square":
            r = int(self.shape_r(born))
            pygame.draw.rect(self.canvas, self.colour, (int(x) - r, int(y) - r, 2 * r, 2 * r))
        elif self.tool == "text":
            img = self.font(int(TEXT_PX[self.size] * self.h)).render(self.text, True, self.colour)
            self.canvas.blit(img, img.get_rect(center=(int(x), int(y))))
            self.text, self.text_stage = "", "keys"

    # ------------------------------------------------------------ update
    def update(self, dt, feet, now):
        self.now = now
        ids = {f.id for f in feet}
        targets = list(self.buttons) if self.toolbar else [self.show_tab]
        if self.tool == "text" and self.text_stage == "keys":
            targets += self.keys

        for f in feet:
            b = next((b for b in targets if b.rect.collidepoint(f.x, f.y)), None)
            st = self.standing.get(f.id)
            if st is None or st[0] is not b:
                st = self.standing[f.id] = [b, now, False]
            if not (b and b.kind == "toggle"):
                self.toggle_block.discard(f.id)
            if b and not st[2] and now - st[1] >= b.dwell:
                st[2] = True
                if b.kind == "toggle":
                    if f.id in self.toggle_block:        # same foot that just toggled: wait until it steps off
                        continue
                    self.toggle_block = {g.id for g in feet}
                self.press(b)

            on_canvas = b is None and f.x >= self.left
            if self.tool == "text" and self.text_stage == "keys" and self.keyboard_rect.collidepoint(f.x, f.y):
                on_canvas = False
            cx, cy = f.x, f.y
            if not on_canvas:
                self.last_pt.pop(f.id, None)
                self.anchor.pop(f.id, None)
                continue

            if self.tool == "brush":
                if now - self.last_paint > 0.6:              # a new stroke: remember the picture for Undo
                    self.push_undo()
                self.last_paint = now
                r = max(1, int(BRUSH_R[self.size] * self.h))
                p0 = self.last_pt.get(f.id, (cx, cy))
                pygame.draw.line(self.canvas, self.colour, p0, (cx, cy), r * 2)
                pygame.draw.circle(self.canvas, self.colour, (int(cx), int(cy)), r)
                pygame.draw.circle(self.canvas, self.colour, (int(p0[0]), int(p0[1])), r)
                self.last_pt[f.id] = (cx, cy)
                continue
            if self.tool == "text" and self.text_stage != "place":
                continue

            # circle / square / placing text: stand still to start, step off to drop it
            a = self.anchor.get(f.id)
            still = PLANT_RADIUS * self.h
            if a is None or (a[0] - cx) ** 2 + (a[1] - cy) ** 2 > still ** 2:
                a = self.anchor[f.id] = [cx, cy, now]
            p = self.pending.get(f.id)
            if p and (p[0] - cx) ** 2 + (p[1] - cy) ** 2 > (still * 2) ** 2:
                del self.pending[f.id]
                self.commit(*p)
            elif not p and now - a[2] >= PLANT_TIME:
                if self.tool == "text":
                    self.commit(a[0], a[1], now)
                    self.anchor[f.id] = [cx, cy, now + 999]  # don't place it twice
                else:
                    self.pending[f.id] = [a[0], a[1], now]

        if self.tool == "text" and self.text_stage == "place" and pygame.mouse.get_pressed()[0]:
            mx, my = pygame.mouse.get_pos()                  # a mouse click places the text at once
            if mx >= self.left:
                self.commit(mx, my, now)
        for fid in list(self.pending):                       # foot lifted: drop its shape
            if fid not in ids:
                self.commit(*self.pending.pop(fid))
        for d in (self.standing, self.last_pt, self.anchor):
            for fid in [k for k in d if k not in ids]:
                del d[fid]
        self.feet = feet

    # ------------------------------------------------------------ draw
    def draw_button(self, surf, b):
        r = b.rect
        selected = ((b.kind == "tool" and b.value == self.tool) or (b.kind == "colour" and b.value == self.colour))
        fill = b.value if b.kind == "colour" else BUTTON
        if b.kind != "toggle":
            pygame.draw.rect(surf, fill, r, border_radius=10)
            pygame.draw.rect(surf, YELLOW if selected else (90, 96, 150), r, 6 if selected else 2, border_radius=10)
        c, s = r.center, min(r.width, r.height)
        if b.kind == "toggle":
            pygame.draw.rect(surf, PANEL, r, border_radius=10)                  # covers the plain button fill
            if self.badge and self.toolbar:
                surf.blit(self.badge, self.badge.get_rect(midleft=(r.left + 4, c[1])))
                draw_text(surf, "HIDE", int(r.height * 0.24), (170, 175, 220), (r.right - int(r.width * 0.2), c[1]))
            else:
                pygame.draw.rect(surf, (90, 96, 150), r, 3, border_radius=10)
                draw_text(surf, "TOOLS", int(r.height * 0.24), WHITE, c)
        elif b.kind == "tool":
            if b.value == "brush":
                pts = [(r.left + r.width * k / 6, c[1] + (s * 0.18 if k % 2 else -s * 0.18)) for k in range(1, 6)]
                pygame.draw.lines(surf, self.colour if self.colour != BUTTON else WHITE, False, pts, max(4, s // 10))
            elif b.value == "circle":
                pygame.draw.circle(surf, WHITE, c, int(s * 0.3))
            elif b.value == "square":
                q = int(s * 0.55)
                pygame.draw.rect(surf, WHITE, (c[0] - q // 2, c[1] - q // 2, q, q))
            else:
                draw_text(surf, "Aa", int(s * 0.42), WHITE, c)
        elif b.kind == "size":
            rad = min(int(r.width * 0.13), max(3, int(BRUSH_R[self.size] * self.h)))
            pygame.draw.circle(surf, WHITE, (r.left + int(r.width * 0.2), c[1]), rad)
            draw_text(surf, "SIZE " + SIZES[self.size], int(min(r.height * 0.24, r.width * 0.16)), WHITE,
                      (r.left + int(r.width * 0.64), c[1]))
        elif b.kind in ("undo", "save", "clear"):
            draw_text(surf, b.kind.upper(), int(min(r.height * 0.26, r.width * 0.22)), WHITE, c)
        elif b.kind == "key":
            label = {"BACK": "<- DELETE", " ": "SPACE"}.get(b.value, b.value)
            col = (60, 150, 80) if b.value == "DONE" else BUTTON
            pygame.draw.rect(surf, col, r, border_radius=12)
            pygame.draw.rect(surf, (120, 128, 190), r, 3, border_radius=12)
            draw_text(surf, label, int(r.height * (0.5 if len(label) == 1 else 0.3)), WHITE, c)
        # small laptop-key hint in the corner of each toolbar button
        hint = {"brush": "B", "circle": "O", "square": "Q", "text": "T", "size": "[ ]", "undo": "Z",
                "save": "S", "clear": "Del", "toggle": "Tab"}.get(b.value if b.kind == "tool" else b.kind)
        if b.kind == "colour":
            hint = str(COLOURS.index(b.value) + 1)
        if hint:
            light = b.kind == "colour" and sum(b.value) > 400
            img = self.font(max(10, int(min(r.width, r.height) * 0.17))).render(hint, True, (40, 40, 60) if light else (170, 175, 220))
            surf.blit(img, (r.left + 8, r.top + 5))
        # progress while someone stands on a button that needs a moment
        for st in self.standing.values():
            if st[0] is b and b.dwell > 0 and not st[2]:
                k = min(1.0, (self.now - st[1]) / b.dwell)
                pygame.draw.rect(surf, YELLOW, (r.left + 6, r.bottom - 14, int((r.width - 12) * k), 8), border_radius=4)

    def draw_help(self, surf):
        w, h, sb = self.w, self.h, self.left
        line = int(h * 0.052)
        panel = pygame.Rect(0, 0, int((w - sb) * 0.8), line * (len(HELP) + 2))
        panel.center = (sb + (w - sb) // 2, h // 2)
        shade = pygame.Surface(panel.size, pygame.SRCALPHA)
        shade.fill((24, 28, 62, 255))
        surf.blit(shade, panel)
        pygame.draw.rect(surf, YELLOW, panel, 4, border_radius=14)
        draw_text(surf, "KEYBOARD SHORTCUTS", int(line * 0.75), YELLOW, (panel.centerx, panel.top + line * 0.7))
        f = self.font(int(line * 0.55))
        split = panel.left + int(panel.width * 0.33)
        for i, (keys, what) in enumerate(HELP):
            y = panel.top + line * (i + 1.6)
            if keys:
                img = f.render(keys, True, YELLOW)
                surf.blit(img, img.get_rect(midright=(split - 20, y)))
            img = f.render(what, True, WHITE)
            surf.blit(img, img.get_rect(midleft=(split + 10, y)))

    def draw(self, surf):
        w, h, sb = self.w, self.h, self.left
        surf.blit(self.canvas, (0, 0))

        # shapes still growing under a foot (not on the canvas yet)
        for x, y, born in self.pending.values():
            rr = int(self.shape_r(born))
            if self.tool == "circle":
                pygame.draw.circle(surf, self.colour, (int(x), int(y)), rr)
                pygame.draw.circle(surf, (120, 120, 120), (int(x), int(y)), rr, 2)
            else:
                pygame.draw.rect(surf, self.colour, (int(x) - rr, int(y) - rr, 2 * rr, 2 * rr))
                pygame.draw.rect(surf, (120, 120, 120), (int(x) - rr, int(y) - rr, 2 * rr, 2 * rr), 2)

        # where each foot is, and how close it is to starting a shape
        for f in self.feet:
            if f.x < sb:
                continue
            ring = (150, 150, 150) if self.colour in (WHITE, YELLOW) else self.colour
            pygame.draw.circle(surf, ring, (int(f.x), int(f.y)), int(h * 0.03), 3)
            a = self.anchor.get(f.id)
            planting = self.tool in ("circle", "square") or (self.tool == "text" and self.text_stage == "place")
            if planting and a and f.id not in self.pending and self.now >= a[2]:
                k = min(1.0, (self.now - a[2]) / PLANT_TIME)
                rect = pygame.Rect(0, 0, h * 0.08, h * 0.08)
                rect.center = (int(f.x), int(f.y))
                pygame.draw.arc(surf, (60, 60, 60), rect, 1.5708, 1.5708 + 6.283 * k, 6)
            if self.tool == "text" and self.text_stage == "place":
                img = self.font(int(TEXT_PX[self.size] * h)).render(self.text, True, self.colour)
                img.set_alpha(120)
                surf.blit(img, img.get_rect(center=(int(f.x), int(f.y))))

        # text tool: the typing box and the floor keyboard
        if self.tool == "text" and self.text_stage == "keys":
            pygame.draw.rect(surf, PANEL, self.keyboard_rect, border_radius=16)
            box = pygame.Rect(self.keyboard_rect.left + 12, self.keyboard_rect.top + 10, self.keyboard_rect.width - 24,
                              int(h * 0.13))
            pygame.draw.rect(surf, WHITE, box, border_radius=10)
            shown = self.text + ("|" if int(self.now * 2) % 2 else " ")
            img = self.font(int(h * 0.08)).render(shown if self.text else "Stand on letters to type...", True,
                                                  self.colour if self.text and self.colour != WHITE else (150, 150, 150))
            surf.blit(img, img.get_rect(midleft=(box.left + 20, box.centery)))
            for k in self.keys:
                self.draw_button(surf, k)
        if self.tool == "text" and self.text_stage == "place" and not self.feet:
            draw_text(surf, f'Stand where "{self.text}" should go  (laptop: Enter = middle)', int(h * 0.045), (90, 90, 90),
                      (sb + (w - sb) // 2, int(h * 0.06)))

        # toolbar, or the little tab that brings it back
        if self.toolbar:
            pygame.draw.rect(surf, PANEL, (0, 0, sb, h))
            for b in self.buttons:
                self.draw_button(surf, b)
        else:
            self.draw_button(surf, self.show_tab)

        if self.show_help:
            self.draw_help(surf)
        if self.now < self.toast_until:
            img = self.font(int(h * 0.045)).render(self.toast, True, WHITE)
            r = img.get_rect(midbottom=(sb + (w - sb) // 2, h - int(h * 0.03)))
            pygame.draw.rect(surf, BLUE, r.inflate(40, 20), border_radius=14)
            surf.blit(img, r)


if __name__ == "__main__":
    run_game(FloorPaint, "Floor Paint")
