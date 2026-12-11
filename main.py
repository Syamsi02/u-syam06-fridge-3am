#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M.

Draws a single 1024x1024 PNG with nothing but the Python standard library:
the inside of a fridge in the small hours, where the leftovers are holding
their nightly meeting, the milk carton stands guard with a flashlight, and
the cake -- one slice lighter than it was at dinner -- pretends nothing
happened. The eggs sleep through all of it.

The picture is painted on a supersampled raster canvas (flat shapes, thick
outlines, bold silhouettes so the joke reads at thumbnail size) and encoded
as a PNG by hand with zlib + struct.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor for anti-aliasing
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
INK = (26, 32, 48)          # outlines / pupils
NIGHT_TOP = (10, 16, 38)    # kitchen wall, top
NIGHT_BOT = (24, 34, 66)    # kitchen wall, bottom
FLOOR = (16, 22, 44)
FRIDGE_BODY = (46, 84, 102)     # teal enamel
FRIDGE_DARK = (32, 60, 76)
DOOR_IN = (214, 230, 238)
INTERIOR_TOP = (255, 246, 214)  # warm bulb light
INTERIOR_BOT = (250, 226, 178)
SHELF = (196, 216, 228)
SHELF_EDGE = (140, 170, 190)
GLOW = (255, 252, 230)
BEAM = (255, 240, 170)
MILK_WHITE = (250, 250, 246)
MILK_BLUE = (58, 118, 196)
CAKE_PINK = (244, 140, 168)
CAKE_DEEP = (224, 102, 140)
CAKE_SPONGE = (252, 228, 176)
CHERRY = (214, 40, 64)
CHEESE = (250, 196, 64)
CHEESE_DEEP = (232, 164, 40)
PICKLE = (96, 168, 80)
PICKLE_DEEP = (66, 132, 56)
MEAT = (176, 92, 58)
MEAT_DEEP = (146, 70, 42)
BONE = (250, 244, 226)
EGG = (252, 248, 238)
CARROT = (240, 128, 48)
LEAF = (84, 168, 84)
JAM = (198, 52, 84)
TABLE = (150, 96, 64)
TABLECLOTH = (252, 250, 244)
PAPER = (255, 255, 252)
RED = (214, 64, 64)
BLUSH = (248, 168, 168)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------------------------------------------------------- canvas
class Canvas:
    """A flat RGB raster; all coordinates are in final-image space."""

    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def rect(self, x0, y0, x1, y1, color):
        xa, xb = round(x0 * SS), round(x1 * SS)
        for y in range(round(y0 * SS), round(y1 * SS) + 1):
            self._span(y, xa, xb, color)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        ya, yb = round(y0 * SS), round(y1 * SS)
        xa, xb = round(x0 * SS), round(x1 * SS)
        span = max(1, yb - ya)
        for y in range(ya, yb + 1):
            self._span(y, xa, xb, lerp(top, bot, (y - ya) / span))

    def ellipse(self, cx, cy, rx, ry, color):
        cxs, cys, rxs, rys = cx * SS, cy * SS, rx * SS, ry * SS
        for y in range(math.floor(cys - rys), math.ceil(cys + rys) + 1):
            t = (y - cys) / rys
            if abs(t) > 1:
                continue
            dx = rxs * math.sqrt(1 - t * t)
            self._span(y, round(cxs - dx), round(cxs + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ring(self, cx, cy, r, wdt, color):
        """A stroked circle, drawn as a thick arc polyline."""
        pts = []
        steps = 72
        for i in range(steps + 1):
            a = 2 * math.pi * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, wdt, color)

    def round_rect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)

    def polygon(self, pts, color):
        sp = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in sp]
        n = len(sp)
        for y in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
            xs = []
            for i in range(n):
                x0, y0 = sp[i]
                x1, y1 = sp[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, round(xs[i]), round(xs[i + 1]), color)

    def line(self, x0, y0, x1, y1, wdt, color):
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * wdt / 2, dx / length * wdt / 2
        self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                      (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color)
        self.circle(x0, y0, wdt / 2, color)
        self.circle(x1, y1, wdt / 2, color)

    def polyline(self, pts, wdt, color):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            self.line(x0, y0, x1, y1, wdt, color)

    def arc(self, cx, cy, rx, ry, a0, a1, wdt, color):
        steps = 40
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, wdt, color)

    # ---- outlined shapes: dark silhouette first, fill inset by the stroke
    def o_ellipse(self, cx, cy, rx, ry, color, wdt=7):
        self.ellipse(cx, cy, rx, ry, INK)
        self.ellipse(cx, cy, rx - wdt, ry - wdt, color)

    def o_circle(self, cx, cy, r, color, wdt=7):
        self.o_ellipse(cx, cy, r, r, color, wdt)

    def o_round_rect(self, x0, y0, x1, y1, r, color, wdt=7):
        self.round_rect(x0, y0, x1, y1, r, INK)
        self.round_rect(x0 + wdt, y0 + wdt, x1 - wdt, y1 - wdt,
                        max(2, r - wdt), color)

    def o_polygon(self, pts, color, wdt=7):
        self.polygon(pts, color)
        ring = pts + [pts[0]]
        self.polyline(ring, wdt, INK)

    def dashed(self, pts, wdt, color, dash=15, gap=11):
        """A dashed polyline through pts (the ghost of the missing slice)."""
        ring = pts + [pts[0]]
        for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
            length = math.hypot(x1 - x0, y1 - y0)
            t = 0.0
            while t < length:
                t1 = min(length, t + dash)
                self.line(x0 + (x1 - x0) * t / length,
                          y0 + (y1 - y0) * t / length,
                          x0 + (x1 - x0) * t1 / length,
                          y0 + (y1 - y0) * t1 / length, wdt, color)
                t += dash + gap


# ---------------------------------------------------------------- faces
def eye(c, cx, cy, r, look_x=0.0, look_y=0.0):
    c.o_ellipse(cx, cy, r, r * 1.15, (255, 255, 255), wdt=4)
    px, py = cx + look_x * r * 0.45, cy + look_y * r * 0.45
    c.circle(px, py, r * 0.48, INK)
    c.circle(px + r * 0.16, py - r * 0.16, r * 0.16, (255, 255, 255))


def closed_eye(c, cx, cy, r):
    c.arc(cx, cy - r * 0.4, r, r * 0.8, math.radians(20),
          math.radians(160), 5, INK)


def brow(c, x0, y0, x1, y1):
    c.line(x0, y0, x1, y1, 8, INK)


def smile(c, cx, cy, r):
    c.arc(cx, cy - r * 0.5, r, r * 0.9, math.radians(25),
          math.radians(155), 6, INK)


def flat_mouth(c, cx, cy, wdt=26):
    c.line(cx - wdt / 2, cy, cx + wdt / 2, cy, 6, INK)


def blush(c, cx, cy, r=13):
    c.ellipse(cx, cy, r, r * 0.62, BLUSH)


# ---------------------------------------------------------------- scene
def draw(c):
    # ---- the dark kitchen
    c.vgrad(0, 0, SIZE, SIZE, NIGHT_TOP, NIGHT_BOT)
    c.rect(0, 930, SIZE, SIZE, FLOOR)
    c.line(0, 930, SIZE, 930, 5, (40, 54, 96))

    # wall clock, hands on three: it is 3 a.m.
    kx, ky = 76, 112
    c.o_circle(kx, ky, 58, (240, 244, 250), wdt=8)
    for k in range(12):
        a = 2 * math.pi * k / 12
        r0 = 40 if k % 3 else 36
        c.line(kx + r0 * math.cos(a), ky + r0 * math.sin(a),
               kx + 46 * math.cos(a), ky + 46 * math.sin(a), 5, INK)
    c.line(kx, ky, kx, ky - 36, 9, INK)      # minute hand up
    c.line(kx, ky, kx + 34, ky, 9, RED)      # hour hand on 3
    c.circle(kx, ky, 8, INK)

    # ---- fridge body and glowing interior
    c.round_rect(140, 70, 812, 962, 36, INK)
    c.round_rect(150, 80, 802, 952, 30, FRIDGE_BODY)
    c.vgrad(168, 118, 764, 916, INTERIOR_TOP, INTERIOR_BOT)
    # bulb glow, a soft wash kept inside the cabinet
    for i in range(9, 0, -1):
        t = i / 9
        c.ellipse(466, 336, 292 * t, 216 * t,
                  lerp(GLOW, INTERIOR_TOP, t * 0.9))
    # side walls in shade, for depth
    c.rect(168, 118, 192, 916, (238, 220, 182))
    c.rect(740, 118, 764, 916, (238, 220, 182))
    # light spilling onto the floor
    c.polygon([(180, 962), (760, 962), (880, 1024), (60, 1024)],
              (58, 64, 92))

    # shelves
    for sy in (402, 648, 884):
        c.rect(168, sy, 764, sy + 16, SHELF)
        c.rect(168, sy + 16, 764, sy + 24, SHELF_EDGE)

    # the bulb itself, hanging from the cabinet roof
    c.line(612, 118, 612, 138, 7, INK)
    c.rect(598, 134, 626, 150, (70, 78, 96))
    c.circle(612, 172, 30, (255, 236, 160))
    c.o_circle(612, 172, 19, (255, 250, 210), wdt=5)

    draw_top_shelf(c)
    draw_meeting(c)
    draw_bottom_shelf(c)
    draw_door(c)


def draw_top_shelf(c):
    """The cake, one slice down, whistling at the ceiling."""
    # plate
    c.o_ellipse(400, 392, 196, 26, (226, 236, 244), wdt=6)
    # cake body with a wedge already gone (right side)
    c.o_round_rect(248, 252, 520, 386, 18, CAKE_SPONGE, wdt=7)
    c.rect(255, 300, 513, 330, CAKE_PINK)          # filling stripe
    # frosting cap with drips
    c.round_rect(240, 222, 528, 272, 22, INK)
    c.round_rect(247, 229, 521, 265, 16, CAKE_PINK)
    for dx in (286, 352, 452):
        c.ellipse(dx, 272, 17, 24, CAKE_PINK)
    # the missing slice: only its ghost remains, dashed where it used to be
    ghost = [(528, 240), (600, 312), (528, 390)]
    c.polygon(ghost, (250, 238, 202))
    c.line(528, 312, 600, 312, 5, CAKE_DEEP)
    c.dashed(ghost, 6, (150, 110, 90))
    # crumbs on the plate, the evidence
    for x, y, r in ((556, 392, 8), (592, 384, 6), (530, 400, 5),
                    (612, 394, 5)):
        c.circle(x, y, r, CAKE_DEEP)
    # cherries that remain
    for x in (300, 384, 468):
        c.o_circle(x, 216, 19, CHERRY, wdt=5)
        c.circle(x - 6, 209, 6, (255, 190, 200))
        c.arc(x + 4, 196, 12, 12, math.radians(200), math.radians(320),
              4, (90, 60, 40))
    # guilty face: eyes slid sideways, mouth a flat line, one sweat drop
    eye(c, 330, 336, 17, look_x=1.0, look_y=-0.4)
    eye(c, 392, 336, 17, look_x=1.0, look_y=-0.4)
    brow(c, 308, 308, 348, 300)
    brow(c, 370, 300, 410, 308)
    flat_mouth(c, 362, 372, 34)
    blush(c, 292, 362)
    blush(c, 434, 362)
    c.polygon([(238, 262), (254, 296), (222, 296)], (120, 190, 240))
    c.circle(238, 298, 16, (120, 190, 240))

    # jam jar beside it, minding its own business
    c.o_round_rect(636, 286, 724, 398, 14, JAM, wdt=6)
    c.o_round_rect(630, 256, 730, 292, 10, RED, wdt=6)
    c.ellipse(668, 330, 12, 34, (232, 120, 150))
    closed_eye(c, 664, 344, 11)
    closed_eye(c, 700, 344, 11)
    smile(c, 682, 366, 12)


def draw_meeting(c):
    """Middle shelf: the leftovers' meeting, milk on guard duty."""
    shelf_y = 648

    # ---- the milk carton, standing guard at the shelf edge
    mx = 252
    # flashlight beam first, so it falls behind the meeting
    c.polygon([(mx + 70, 502), (716, 542), (716, 648), (mx + 70, 556)],
              (255, 224, 116))
    c.polygon([(mx + 70, 516), (716, 576), (716, 640), (mx + 70, 546)],
              (255, 240, 170))
    c.line(mx + 70, 502, 716, 542, 5, (240, 196, 84))
    # carton body and folded top
    c.o_round_rect(mx - 56, 452, mx + 56, shelf_y, 10, MILK_WHITE, wdt=7)
    c.o_polygon([(mx - 56, 452), (mx, 404), (mx + 56, 452)],
                MILK_BLUE, wdt=7)
    c.rect(mx - 49, 520, mx + 49, 572, MILK_BLUE)   # label band
    # sheriff's star pinned to the label: guard duty is official
    star = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 19 if i % 2 == 0 else 8
        star.append((mx + r * math.cos(a), 546 + r * math.sin(a)))
    c.polygon(star, (250, 204, 64))
    # stern guard face
    eye(c, mx - 24, 488, 13, look_x=0.9)
    eye(c, mx + 24, 488, 13, look_x=0.9)
    brow(c, mx - 40, 464, mx - 8, 474)
    brow(c, mx + 40, 464, mx + 8, 474)
    flat_mouth(c, mx, 510, 26)
    # arm holding the flashlight out
    c.line(mx + 48, 540, mx + 86, 532, 15, INK)
    c.line(mx + 48, 540, mx + 86, 532, 8, MILK_WHITE)
    c.o_polygon([(mx + 78, 516), (mx + 112, 506), (mx + 112, 556),
                 (mx + 78, 548)], (70, 78, 96), wdt=6)
    c.ellipse(mx + 112, 531, 8, 25, (255, 250, 200))
    # little boots
    c.o_round_rect(mx - 48, shelf_y - 4, mx - 8, shelf_y + 14, 7,
                   (70, 78, 96), wdt=5)
    c.o_round_rect(mx + 8, shelf_y - 4, mx + 48, shelf_y + 14, 7,
                   (70, 78, 96), wdt=5)

    # ---- the meeting table
    tx, ty = 520, 596
    c.polygon([(tx - 16, ty + 18), (tx + 16, ty + 18),
               (tx + 30, shelf_y), (tx - 30, shelf_y)], TABLE)
    c.o_ellipse(tx, ty, 168, 40, TABLECLOTH, wdt=7)
    c.ellipse(tx, ty - 4, 140, 30, (238, 240, 246))
    # the agenda: a tiny chart on an easel at the head of the table
    ex, ey = tx + 196, 520
    c.line(ex - 34, shelf_y, ex, ey + 58, 8, TABLE)
    c.line(ex + 34, shelf_y, ex, ey + 58, 8, TABLE)
    c.o_round_rect(ex - 52, ey - 64, ex + 52, ey + 62, 8, PAPER, wdt=6)
    c.polyline([(ex - 36, ey + 34), (ex - 14, ey + 6), (ex + 4, ey + 20),
                (ex + 34, ey - 34)], 8, RED)
    c.circle(ex + 34, ey - 34, 8, RED)
    c.line(ex - 36, ey + 44, ex + 36, ey + 44, 5, (170, 180, 196))

    # drumstick, chairing the meeting, pointer raised
    dx, dy = tx - 108, 512
    c.o_ellipse(dx, dy, 52, 64, MEAT, wdt=7)
    c.ellipse(dx - 18, dy - 26, 20, 30, (200, 122, 80))
    c.line(dx + 30, dy - 52, dx + 66, dy - 92, 17, INK)
    c.line(dx + 30, dy - 52, dx + 66, dy - 92, 9, BONE)
    c.circle(dx + 72, dy - 98, 14, BONE)
    c.circle(dx + 56, dy - 104, 13, BONE)
    eye(c, dx - 18, dy - 6, 12, look_x=0.8, look_y=-0.5)
    eye(c, dx + 16, dy - 6, 12, look_x=0.8, look_y=-0.5)
    smile(c, dx, dy + 26, 15)
    blush(c, dx - 34, dy + 16, 11)
    # its pointer arm, mid-presentation
    c.line(dx + 44, dy + 30, dx + 96, dy - 16, 13, INK)
    c.line(dx + 44, dy + 30, dx + 96, dy - 16, 6, MEAT_DEEP)
    c.line(dx + 96, dy - 16, dx + 150, dy - 44, 5, TABLE)

    # cheese wedge, taking notes
    cx, cy = tx + 8, 540
    c.o_polygon([(cx - 58, cy + 56), (cx + 62, cy + 56), (cx + 62, cy - 34)],
                CHEESE, wdt=7)
    for hx, hy, hr in ((cx + 34, cy + 30, 13), (cx + 2, cy + 42, 9),
                       (cx + 44, cy - 2, 8)):
        c.circle(hx, hy, hr, CHEESE_DEEP)
    eye(c, cx + 22, cy + 8, 11, look_x=0.6, look_y=0.7)
    eye(c, cx + 50, cy + 8, 11, look_x=0.6, look_y=0.7)
    smile(c, cx + 36, cy + 32, 11)

    # pickle, arms crossed, unimpressed
    px, py = tx + 128, 552
    c.o_ellipse(px, py, 34, 62, PICKLE, wdt=7)
    for bx, by in ((px - 14, py - 30), (px + 12, py - 6),
                   (px - 10, py + 26), (px + 14, py + 40)):
        c.circle(bx, by, 6, PICKLE_DEEP)
    eye(c, px - 13, py - 34, 10, look_x=-0.7)
    eye(c, px + 13, py - 34, 10, look_x=-0.7)
    brow(c, px - 24, py - 52, px - 4, py - 46)
    brow(c, px + 24, py - 52, px + 4, py - 46)
    c.arc(px, py + 6, 13, 11, math.radians(205), math.radians(335),
          6, INK)  # frown
    c.line(px - 30, py + 18, px + 28, py + 40, 12, INK)
    c.line(px - 30, py + 18, px + 28, py + 40, 6, PICKLE_DEEP)
    c.line(px + 30, py + 18, px - 28, py + 40, 12, INK)
    c.line(px + 30, py + 18, px - 28, py + 40, 6, PICKLE_DEEP)


def draw_bottom_shelf(c):
    """Eggs asleep in their carton; a carrot keeping watch over them."""
    # leftover tub, still awake, watching the meeting from below
    lx = 228
    c.o_round_rect(lx - 46, 792, lx + 46, 884, 10, (250, 214, 120), wdt=6)
    c.o_round_rect(lx - 52, 768, lx + 52, 796, 9, RED, wdt=6)
    eye(c, lx - 17, 828, 10, look_x=0.8, look_y=-0.6)
    eye(c, lx + 17, 828, 10, look_x=0.8, look_y=-0.6)
    smile(c, lx, 854, 12)
    # egg carton
    c.o_round_rect(300, 812, 604, 884, 14, (196, 164, 128), wdt=7)
    c.rect(307, 812, 597, 836, (214, 184, 148))
    for i, ex in enumerate((356, 452, 548)):
        ey = 782 - (10 if i == 1 else 0)
        c.o_ellipse(ex, ey, 42, 52, EGG, wdt=6)
        closed_eye(c, ex - 15, ey - 2, 11)
        closed_eye(c, ex + 15, ey - 2, 11)
        smile(c, ex, ey + 22, 10)
        blush(c, ex - 26, ey + 14, 10)
        blush(c, ex + 26, ey + 14, 10)
    # Zzz drifting up
    for zx, zy, s in ((590, 716, 15), (616, 680, 20), (646, 638, 27)):
        c.polyline([(zx - s / 2, zy - s / 2), (zx + s / 2, zy - s / 2),
                    (zx - s / 2, zy + s / 2), (zx + s / 2, zy + s / 2)],
                   7, (120, 150, 210))

    # carrot, wide awake, guarding the eggs
    kx, ky = 672, 884
    c.o_polygon([(kx - 34, 724), (kx + 34, 724), (kx, ky)], CARROT, wdt=7)
    for yy, ww in ((768, 24), (808, 17), (844, 11)):
        c.line(kx - ww, yy, kx + ww, yy, 6, (204, 100, 36))
    for a in (-50, -90, -130):
        rad = math.radians(a)
        c.line(kx, 724, kx + 62 * math.cos(rad), 724 + 62 * math.sin(rad),
               13, INK)
        c.line(kx, 724, kx + 62 * math.cos(rad), 724 + 62 * math.sin(rad),
               7, LEAF)
    eye(c, kx - 14, 752, 10, look_x=-0.8)
    eye(c, kx + 14, 752, 10, look_x=-0.8)
    smile(c, kx, 778, 11)


def draw_door(c):
    """The open door, swung toward the viewer on the right."""
    c.o_polygon([(812, 96), (972, 150), (972, 920), (812, 962)],
                FRIDGE_DARK, wdt=8)
    c.polygon([(830, 140), (952, 182), (952, 884), (830, 918)], DOOR_IN)
    # door shelves with bottles, silhouetted against the dark kitchen
    for sy in (420, 660, 884):
        c.polygon([(836, sy), (946, sy - 26), (946, sy - 6), (836, sy + 20)],
                  SHELF_EDGE)
    # ketchup bottle, top door shelf, dozing
    c.o_round_rect(862, 296, 922, 414, 14, RED, wdt=6)
    c.o_polygon([(876, 296), (892, 258), (908, 296)], RED, wdt=6)
    c.rect(868, 340, 916, 388, PAPER)
    c.circle(892, 364, 15, RED)
    c.line(892, 349, 892, 340, 5, LEAF)
    closed_eye(c, 882, 322, 8)
    closed_eye(c, 904, 322, 8)
    # juice carton, middle door shelf, straw at the ready
    c.line(906, 520, 928, 472, 11, INK)
    c.line(906, 520, 928, 472, 6, (240, 240, 246))
    c.o_round_rect(862, 540, 922, 654, 8, (244, 160, 64), wdt=6)
    c.o_polygon([(862, 540), (892, 506), (922, 540)], (224, 132, 44), wdt=6)
    c.circle(892, 592, 20, (252, 214, 120))
    eye(c, 880, 572, 8, look_x=-0.8)
    eye(c, 904, 572, 8, look_x=-0.8)
    smile(c, 892, 622, 10)
    # pickle jar on the bottom door shelf, pickles pressed to the glass
    c.o_round_rect(860, 762, 924, 878, 12, (196, 228, 200), wdt=6)
    c.o_round_rect(854, 734, 930, 766, 9, (70, 140, 90), wdt=6)
    for jx in (880, 904):
        c.o_ellipse(jx, 826, 13, 42, PICKLE, wdt=5)
    eye(c, 880, 806, 7, look_x=-0.8)
    eye(c, 904, 806, 7, look_x=-0.8)
    # handle
    c.line(958, 470, 958, 600, 14, (150, 180, 196))


# ---------------------------------------------------------------- output
def downsample(buf):
    """Box-filter the supersampled canvas down to SIZE x SIZE."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += buf[i]
                    acc[1] += buf[i + 1]
                    acc[2] += buf[i + 2]
            o = (y * SIZE + x) * 3
            n = SS * SS
            out[o] = acc[0] // n
            out[o + 1] = acc[1] // n
            out[o + 2] = acc[2] // n
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw(canvas)
    data = png_bytes(downsample(canvas.buf))
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError:
        with open("entry.png", "wb") as fh:
            fh.write(data)


if __name__ == "__main__":
    main()
