#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure-stdlib procedural illustration: a small span rasterizer renders the
scene at 2x supersampling, box-downsamples to 1024x1024 and writes a PNG
with zlib/struct. Deterministic, no external assets.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS

# ---------- palette ----------
INK      = (38, 34, 52)     # cartoon outline
WALL_TOP = (24, 38, 68)
WALL_BOT = (52, 82, 116)
WALL_LINE = (18, 30, 54)
SPACE    = (7, 16, 40)
SPACE2   = (16, 36, 78)
EARTH    = (46, 128, 214)
EARTH_DK = (28, 84, 168)
LAND     = (74, 178, 108)
LAND2    = (232, 196, 128)
CLOUD    = (245, 250, 255)
ATMO     = (140, 220, 255)
METAL    = (148, 166, 188)
METAL_DK = (92, 110, 138)
METAL_LT = (205, 220, 238)
FUR      = (233, 152, 74)   # corgi orange
FUR_DK   = (205, 116, 48)
FUR_LT   = (250, 190, 112)
CREAM    = (255, 244, 224)
PINK     = (255, 158, 170)
PINK_DK  = (240, 110, 132)
BLUSH    = (255, 140, 140)
NOSE     = (52, 38, 44)
MOUTH    = (128, 44, 52)
TONGUE   = (255, 128, 150)
SUIT     = (244, 248, 252)
SUIT_SH  = (196, 212, 230)
ORANGE   = (255, 122, 60)
ORANGE_DK = (232, 88, 36)
TEAL     = (46, 196, 196)
NOODLE   = (255, 216, 118)
NOODLE_DK = (232, 168, 62)
BROTH    = (244, 158, 52)
BROTH_LT = (255, 196, 96)
CUP      = (226, 62, 58)
CUP_DK   = (178, 40, 44)
WOOD     = (150, 96, 52)
WOOD_DK  = (112, 68, 36)
GLASS    = (190, 232, 255)
WHITE    = (255, 255, 255)
GREEN_ON = (84, 200, 96)
SHRIMP   = (255, 150, 128)
SHRIMP_DK = (244, 104, 88)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)
        self.clip = None        # (cx, cy, r) in supersampled coords

    # -- low level span fill, coords in output (1024) space, may be float --
    def span(self, y, x0, x1, col, alpha=255):
        yi = int(round(y * SS))
        if yi < 0 or yi >= SH:
            return
        a = int(round(x0 * SS)); b = int(round(x1 * SS))
        if a > b:
            a, b = b, a
        if self.clip is not None:
            cx, cy, r = self.clip
            dy = yi - cy
            if abs(dy) >= r:
                return
            half = int(math.sqrt(r * r - dy * dy))
            a = max(a, int(cx - half)); b = min(b, int(cx + half))
        a = max(a, 0); b = min(b, SW - 1)
        if b < a:
            return
        row = yi * SW * 3
        if alpha >= 255:
            self.px[row + a * 3: row + (b + 1) * 3] = bytes(col) * (b - a + 1)
        else:
            ia = 255 - alpha
            seg = self.px[row + a * 3: row + (b + 1) * 3]
            out = bytearray(len(seg))
            cr, cg, cb = col
            for i in range(0, len(seg), 3):
                out[i]     = (cr * alpha + seg[i] * ia) // 255
                out[i + 1] = (cg * alpha + seg[i + 1] * ia) // 255
                out[i + 2] = (cb * alpha + seg[i + 2] * ia) // 255
            self.px[row + a * 3: row + (b + 1) * 3] = out

    def ellipse(self, cx, cy, rx, ry, col, alpha=255, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline, alpha)
        steps = max(2, int(ry * SS))
        for i in range(-steps, steps + 1):
            dy = i / SS
            t = 1.0 - (dy / ry) ** 2
            if t < 0:
                continue
            half = rx * math.sqrt(t)
            self.span(cy + dy, cx - half, cx + half, col, alpha)

    def circle(self, cx, cy, r, col, alpha=255, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, col, alpha, outline, ow)

    def rect(self, x, y, w, h, col, alpha=255):
        for i in range(int(h * SS) + 1):
            self.span(y + i / SS, x, x + w, col, alpha)

    def rrect(self, x, y, w, h, r, col, alpha=255, outline=None, ow=5):
        if outline is not None:
            self.rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline, alpha)
        self.rect(x + r, y, w - 2 * r, h, col, alpha)
        self.rect(x, y + r, w, h - 2 * r, col, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, col, alpha)

    def poly(self, pts, col, alpha=255, outline=None, ow=5):
        ys = [p[1] for p in pts]
        y0, y1 = min(ys), max(ys)
        n = len(pts)
        steps = max(2, int((y1 - y0) * SS))
        for i in range(steps + 1):
            y = y0 + (y1 - y0) * i / steps
            xs = []
            for j in range(n):
                x1, yy1 = pts[j]; x2, yy2 = pts[(j + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    xs.append(x1 + (x2 - x1) * (y - yy1) / (yy2 - yy1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(y, xs[k], xs[k + 1], col, alpha)
        if outline is not None:
            for j in range(n):
                self.capsule(pts[j], pts[(j + 1) % n], ow / 2, outline, alpha)

    def capsule(self, p1, p2, r, col, alpha=255, outline=None, ow=4):
        if outline is not None:
            self.capsule(p1, p2, r + ow, outline, alpha)
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        n = max(1, int(dist / max(2.0, r * 0.55)))
        for i in range(n + 1):
            t = i / n
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, r, col, alpha)

    def stroke(self, pts, r, col, alpha=255, outline=None, ow=3):
        if outline is not None:
            self.stroke(pts, r + ow, outline, alpha)
        for i in range(len(pts) - 1):
            self.capsule(pts[i], pts[i + 1], r, col, alpha)

    def bezier(self, p0, p1, p2, p3, r, col, alpha=255, outline=None, ow=3, n=42):
        pts = []
        for i in range(n + 1):
            t = i / n; u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u*u*t * p1[0] + 3 * u*t*t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u*u*t * p1[1] + 3 * u*t*t * p2[1] + t**3 * p3[1]))
        self.stroke(pts, r, col, alpha, outline, ow)
        return pts

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, alpha=255, outline=None, ow=3, rot=0.0):
        n = max(8, int(abs(a1 - a0) * max(rx, ry) / 2.2))
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            x, y = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
        self.stroke(pts, r, col, alpha, outline, ow)
        return pts

    def set_clip(self, cx, cy, r):
        old = self.clip
        self.clip = (cx * SS, cy * SS, r * SS)
        return old

    def restore_clip(self, old):
        self.clip = old


# ---------- scene pieces ----------

def star(cv, x, y, r, col=WHITE, alpha=255):
    cv.poly([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
             (x + r * 0.28, y + r * 0.28), (x, y + r),
             (x - r * 0.28, y + r * 0.28), (x - r, y),
             (x - r * 0.28, y - r * 0.28)], col, alpha)


def draw_wall(cv, top, bot):
    for i in range(SH):
        y = i / SS
        cv.span(y, 0, W - 1, lerp(top, bot, i / SH))
    # panel seams + rivets
    for x in (128, 896):
        cv.rect(x, 0, 4, H, WALL_LINE, 120)
    for y in (120, 904):
        cv.rect(0, y, W, 4, WALL_LINE, 120)
    for x in range(48, 1024, 96):
        for y in (60, 964):
            cv.circle(x, y, 6, METAL_DK)
            cv.circle(x - 2, y - 2, 2.5, METAL_LT)
    # little status lights, top corners
    for i, col in enumerate((TEAL, ORANGE, (255, 220, 90))):
        cv.circle(70 + i * 34, 84, 9, col, outline=INK, ow=3)
        cv.circle(954 - i * 34, 84, 9, col, outline=INK, ow=3)


def draw_window(cv, cx, cy, r, earth_dx, earth_dy, earth_r, seed=7):
    # outer metal porthole
    cv.circle(cx, cy, r + 34, METAL_DK, outline=INK, ow=6)
    cv.circle(cx, cy, r + 20, METAL)
    cv.circle(cx, cy, r + 6, METAL_LT)
    old = cv.set_clip(cx, cy, r)
    # space gradient (concentric, offset toward top-left light)
    for i in range(24, 0, -1):
        t = i / 24
        cv.circle(cx - r * 0.25 * t, cy - r * 0.3 * t, r * t,
                  lerp(SPACE2, SPACE, t))
    # stars (deterministic LCG)
    s = seed
    for _ in range(130):
        s = (s * 1103515245 + 12345) % (2 ** 31)
        x = cx - r + (s % 1000) / 1000 * 2 * r
        s = (s * 1103515245 + 12345) % (2 ** 31)
        y = cy - r + (s % 1000) / 1000 * 2 * r
        s = (s * 1103515245 + 12345) % (2 ** 31)
        rad = 1.2 + (s % 100) / 100 * 2.6
        cv.circle(x, y, rad, WHITE, 140 + s % 115)
    for x, y, rad in ((cx - r * .62, cy - r * .55, 13), (cx + r * .7, cy - r * .62, 10),
                      (cx + r * .82, cy + r * .1, 8), (cx - r * .8, cy + r * .3, 9)):
        star(cv, x, y, rad, (255, 246, 200))
    # Earth
    ex, ey = cx + earth_dx, cy + earth_dy
    cv.circle(ex, ey, earth_r + 10, ATMO, 90)
    cv.circle(ex, ey, earth_r, EARTH)
    old2 = cv.set_clip(ex, ey, earth_r)
    # ocean shading: darker toward lower right
    for i in range(10, 0, -1):
        t = i / 10
        cv.circle(ex + earth_r * .55 * t, ey + earth_r * .6 * t,
                  earth_r * (0.35 + 0.65 * t), lerp(EARTH, EARTH_DK, t * 0.85), 70)
    # continents (blobs)
    blobs = [(-.48, -.38, .26, .18, LAND), (-.16, -.52, .2, .13, LAND2),
             (.3, -.3, .23, .16, LAND), (.02, .02, .27, .19, LAND),
             (-.52, .2, .15, .18, LAND), (.5, .28, .2, .15, LAND),
             (-.08, .52, .23, .13, LAND), (.64, -.52, .14, .1, LAND2),
             (-.3, -.08, .16, .12, LAND)]
    for dx, dy, rx, ry, col in blobs:
        bx, by = ex + dx * earth_r, ey + dy * earth_r
        cv.ellipse(bx, by, rx * earth_r, ry * earth_r, col)
        cv.ellipse(bx + rx * earth_r * .5, by + ry * earth_r * .4,
                   rx * earth_r * .6, ry * earth_r * .65, col)
        cv.ellipse(bx - rx * earth_r * .45, by + ry * earth_r * .3,
                   rx * earth_r * .5, ry * earth_r * .55, col)
    # polar cap + cloud swirls
    cv.ellipse(ex, ey - earth_r * .96, earth_r * .34, earth_r * .12, WHITE, 230)
    clouds = [(-.42, -.55, .26), (.18, -.44, .32), (.55, -.08, .24),
              (-.28, .16, .34), (.3, .46, .3), (-.58, .48, .22), (.02, .76, .26)]
    for dx, dy, ln in clouds:
        bx, by = ex + dx * earth_r, ey + dy * earth_r
        cv.ellipse(bx, by, ln * earth_r, earth_r * .05, CLOUD, 150)
        cv.ellipse(bx + ln * earth_r * .4, by - earth_r * .05,
                   ln * earth_r * .55, earth_r * .045, CLOUD, 150)
    # terminator shadow
    cv.ellipse(ex + earth_r * .95, ey + earth_r * .35, earth_r * .75,
               earth_r * 1.05, (6, 18, 48), 110)
    cv.restore_clip(old2)
    # atmosphere rim light (upper-left)
    cv.arc(ex, ey, earth_r + 3, earth_r + 3, math.pi * .75, math.pi * 1.55,
           5, ATMO, 220)
    cv.restore_clip(old)
    # porthole bolts + glass sheen
    for i in range(12):
        a = i * math.pi / 6 + 0.26
        bx, by = cx + (r + 20) * math.cos(a), cy + (r + 20) * math.sin(a)
        cv.circle(bx, by, 8, METAL_DK, outline=INK, ow=2.5)
        cv.circle(bx - 2.5, by - 2.5, 3, METAL_LT)
    cv.arc(cx, cy, r - 26, r - 26, math.pi * 1.08, math.pi * 1.42, 7, (86, 116, 160))


def draw_shrimp(cv, x, y, s, flip=1):
    """Little curled shrimp; flip mirrors it."""
    pts = []
    for i in range(13):
        a = -0.4 + i / 12 * 3.6
        pts.append((x + flip * math.cos(a) * 30 * s, y + math.sin(a) * 26 * s))
    cv.stroke(pts, 13 * s, SHRIMP, outline=INK, ow=3.5 * s)
    for i in range(1, 12, 2):   # segment stripes
        px, py = pts[i]
        cv.circle(px, py, 12.5 * s, SHRIMP_DK, 130)
    hx, hy = pts[0]
    cv.circle(hx, hy, 15 * s, SHRIMP, outline=INK, ow=3.5 * s)
    cv.circle(hx + flip * 5 * s, hy - 4 * s, 3.4 * s, INK)      # eye
    cv.circle(hx + flip * 6.5 * s, hy - 5.5 * s, 1.4 * s, WHITE)
    tx, ty = pts[-1]                                             # tail fan
    cv.poly([(tx, ty), (tx + flip * 26 * s, ty - 14 * s),
             (tx + flip * 30 * s, ty + 4 * s), (tx + flip * 24 * s, ty + 18 * s)],
            SHRIMP_DK, outline=INK, ow=3 * s)
    cv.bezier((hx, hy - 10 * s), (hx + flip * 30 * s, hy - 42 * s),
              (hx + flip * 62 * s, hy - 30 * s), (hx + flip * 78 * s, hy - 52 * s),
              2.6 * s, SHRIMP_DK)                                # antenna


def draw_egg(cv, x, y, s, rot=0.0):
    cv.ellipse(x, y, 30 * s, 23 * s, WHITE, outline=INK, ow=3.5 * s)
    cv.ellipse(x, y, 15 * s, 12 * s, (255, 176, 32))
    cv.ellipse(x - 5 * s, y - 5 * s, 5 * s, 4 * s, (255, 214, 110))


def draw_naruto(cv, x, y, s):
    cv.circle(x, y, 21 * s, WHITE, outline=INK, ow=3.5 * s)
    pts = []
    for i in range(31):
        a = i / 30 * math.pi * 3.4
        rr = (2 + i / 30 * 13) * s
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    cv.stroke(pts, 2.4 * s, PINK_DK)


def droplet(cv, x, y, r, col=BROTH_LT):
    cv.circle(x, y, r, col, outline=NOODLE_DK, ow=2.5)
    cv.circle(x - r * .35, y - r * .4, r * .32, WHITE, 220)


def draw_bowl(cv, cx, cy, s):
    """Floating instant-ramen cup. (cx,cy) = centre of the rim."""
    w = 128 * s          # half rim width
    depth = 150 * s
    # cup body (slightly tapered trapezoid with rounded bottom)
    body = [(cx - w, cy), (cx + w, cy), (cx + w * .78, cy + depth * .86),
            (cx + w * .45, cy + depth), (cx - w * .45, cy + depth),
            (cx - w * .78, cy + depth * .86)]
    cv.poly(body, CUP, outline=INK, ow=6 * s)
    # shading + stripes
    cv.poly([(cx + w * .35, cy + 6 * s), (cx + w * .97, cy + 4 * s),
             (cx + w * .76, cy + depth * .84), (cx + w * .45, cy + depth * .97),
             (cx + w * .3, cy + depth * .6)], CUP_DK, 120)
    for i, t in enumerate((0.3, 0.52, 0.74)):
        y = cy + depth * t
        half = w * (1 - 0.2 * t)
        cv.capsule((cx - half + 8 * s, y), (cx + half - 8 * s, y),
                   7 * s, (255, 214, 120) if i % 2 == 0 else WHITE, 235)
    # paw-print logo on the cup
    lx, ly = cx - w * .38, cy + depth * .52
    cv.ellipse(lx, ly + 10 * s, 17 * s, 13 * s, WHITE)
    for dx, dy in ((-20, -8), (-7, -15), (7, -15), (20, -8)):
        cv.ellipse(lx + dx * s, ly + dy * s, 7 * s, 9 * s, WHITE)
    # rim + broth
    cv.ellipse(cx, cy, w + 8 * s, 34 * s, WHITE, outline=INK, ow=6 * s)
    cv.ellipse(cx, cy, w - 6 * s, 27 * s, BROTH)
    cv.ellipse(cx - w * .3, cy - 4 * s, w * .45, 15 * s, BROTH_LT, 160)
    # noodle mound swirls
    for dx, dy, rx in ((-58, -2, 46), (6, -8, 52), (64, 0, 42), (-16, 6, 48)):
        cv.ellipse(cx + dx * s, cy + dy * s, rx * s, 15 * s, NOODLE,
                   outline=NOODLE_DK, ow=3 * s)
    for dx, dy in ((-70, -6), (-30, -12), (18, -14), (58, -8), (0, 2)):
        cv.arc(cx + dx * s, cy + dy * s, 20 * s, 8 * s, math.pi, math.pi * 2,
               3.4 * s, NOODLE_DK)
    # toppings
    draw_egg(cv, cx - w * .52, cy - 14 * s, 0.95 * s)
    draw_naruto(cv, cx + w * .55, cy - 12 * s, 0.95 * s)
    draw_shrimp(cv, cx + w * .12, cy - 26 * s, 0.8 * s)
    for dx, dy in ((-92, 4), (-8, -18), (38, 8), (92, 2), (-44, 10)):
        cv.circle(cx + dx * s, cy + dy * s, 7.5 * s, GREEN_ON,
                  outline=(46, 150, 62), ow=2.5 * s)
        cv.circle(cx + dx * s, cy + dy * s, 3.4 * s, (205, 255, 205))


def noodle_bundle(cv, tip_x, tip_y, bowl_x, bowl_y, s=1.0, strands=7):
    """Wavy strands hanging from chopstick tip down into the bowl."""
    for k in range(strands):
        off = (k - (strands - 1) / 2) * 11 * s
        pts = []
        n = 26
        for i in range(n + 1):
            t = i / n
            x = tip_x + off * (1 - t * 0.4) + (bowl_x - tip_x) * t * t \
                + math.sin(t * 9 + k * 1.7) * 9 * s * math.sin(t * math.pi)
            y = tip_y + (bowl_y - tip_y) * t
            pts.append((x, y))
        cv.stroke(pts, 4.6 * s, NOODLE, outline=NOODLE_DK, ow=2.2 * s)


def draw_corgi(cv, hx, hy, s, look=(1, -1), paw_r=None, paw_l=None):
    """Corgi astronaut. (hx,hy) = head centre, s = scale (head rx ~150s).
    paw_r / paw_l: absolute paw positions (right paw holds chopsticks)."""
    def X(dx): return hx + dx * s
    def Y(dy): return hy + dy * s

    # --- backpack (behind body, peeking left) ---
    cv.rrect(X(-215), Y(120), 120 * s, 230 * s, 34 * s, METAL,
             outline=INK, ow=6 * s)
    cv.rrect(X(-198), Y(145), 86 * s, 74 * s, 18 * s, TEAL, outline=INK, ow=4 * s)
    cv.circle(X(-155), Y(265), 24 * s, ORANGE, outline=INK, ow=4 * s)
    cv.circle(X(-155), Y(265), 10 * s, WHITE)
    for i in range(3):
        cv.circle(X(-190 + i * 34), Y(320), 8 * s, (255, 220, 90), outline=INK, ow=3 * s)
    # oxygen hose from pack to collar
    cv.bezier((X(-155), Y(185)), (X(-232), Y(130)), (X(-212), Y(30)),
              (X(-142), Y(118)), 10 * s, METAL_DK, outline=INK, ow=3.5 * s)
    cv.bezier((X(-155), Y(185)), (X(-232), Y(130)), (X(-212), Y(30)),
              (X(-142), Y(118)), 4 * s, METAL_LT)

    # --- tail (fluffy, poking out left of the suit) ---
    cv.ellipse(X(-168), Y(330), 52 * s, 44 * s, FUR, outline=INK, ow=6 * s)
    cv.ellipse(X(-185), Y(318), 34 * s, 30 * s, CREAM)

    # --- legs (stubby, floating kicks) ---
    # left leg kicked out, right leg bent down
    cv.capsule((X(-80), Y(360)), (X(-165), Y(445)), 46 * s, SUIT,
               outline=INK, ow=6 * s)
    cv.capsule((X(85), Y(365)), (X(140), Y(470)), 46 * s, SUIT,
               outline=INK, ow=6 * s)
    cv.capsule((X(-140), Y(425)), (X(-168), Y(448)), 47 * s, ORANGE)   # cuffs
    cv.capsule((X(128), Y(445)), (X(142), Y(472)), 47 * s, ORANGE)
    # boots
    cv.ellipse(X(-195), Y(465), 52 * s, 36 * s, ORANGE_DK, outline=INK, ow=6 * s)
    cv.ellipse(X(-212), Y(452), 26 * s, 15 * s, (255, 170, 120))
    cv.ellipse(X(155), Y(505), 40 * s, 52 * s, ORANGE_DK, outline=INK, ow=6 * s)
    cv.ellipse(X(142), Y(478), 16 * s, 24 * s, (255, 170, 120))

    # --- torso suit ---
    cv.ellipse(X(0), Y(285), 168 * s, 158 * s, SUIT, outline=INK, ow=7 * s)
    cv.ellipse(X(78), Y(320), 105 * s, 128 * s, SUIT_SH, 110)          # shade
    cv.ellipse(X(-62), Y(225), 78 * s, 92 * s, WHITE, 150)            # light
    # belly panel + zipper
    cv.ellipse(X(0), Y(330), 104 * s, 96 * s, (255, 238, 214), outline=INK, ow=4 * s)
    cv.capsule((X(0), Y(320)), (X(0), Y(392)), 4 * s, METAL_DK)
    # chest control box
    cv.rrect(X(-58), Y(238), 116 * s, 74 * s, 16 * s, METAL, outline=INK, ow=5 * s)
    cv.rrect(X(-46), Y(249), 52 * s, 30 * s, 8 * s, (24, 60, 80))
    for i in range(4):   # tiny graph bars on the screen
        cv.rect(X(-40 + i * 12), Y(273 - (i * 7) % 16), 7 * s,
                (6 + (i * 7) % 16) * s, TEAL)
    for i, col in enumerate((CUP, (255, 220, 90), GREEN_ON)):
        cv.circle(X(28), Y(255 + i * 22), 8.5 * s, col, outline=INK, ow=3 * s)
    # mission patch: paw planet
    cv.circle(X(124), Y(300), 31 * s, (38, 84, 150), outline=WHITE, ow=5 * s)
    cv.ellipse(X(124), Y(309), 13 * s, 10 * s, WHITE)
    for dx, dy in ((-15, -4), (-5, -11), (5, -11), (15, -4)):
        cv.ellipse(X(124 + dx), Y(300 + dy), 5.5 * s, 7 * s, WHITE)
    cv.arc(X(124), Y(300), 37 * s, 13 * s, math.pi * .15, math.pi * .95,
           4 * s, (255, 220, 90), rot=-0.35)
    # belt
    cv.arc(X(0), Y(352), 148 * s, 52 * s, math.pi * .14, math.pi * .86,
           14 * s, ORANGE, outline=INK, ow=4 * s)
    cv.rrect(X(-26), Y(392), 52 * s, 34 * s, 9 * s, (255, 220, 90),
             outline=INK, ow=4 * s)

    # --- arms ---
    if paw_l is None:
        paw_l = (X(-235), Y(215))
    if paw_r is None:
        paw_r = (X(225), Y(150))
    # left arm waving out
    cv.capsule((X(-140), Y(230)), ((X(-140) + paw_l[0]) / 2 - 14 * s,
                                   (Y(230) + paw_l[1]) / 2 + 26 * s),
               42 * s, SUIT, outline=INK, ow=6 * s)
    cv.capsule(((X(-140) + paw_l[0]) / 2 - 14 * s, (Y(230) + paw_l[1]) / 2 + 26 * s),
               paw_l, 40 * s, SUIT, outline=INK, ow=6 * s)
    cv.capsule(paw_l, (paw_l[0] + 26 * s, paw_l[1] + 10 * s), 41 * s, ORANGE)
    # right arm reaching to chopsticks
    elbow = ((X(140) + paw_r[0]) / 2 + 20 * s, (Y(230) + paw_r[1]) / 2 + 34 * s)
    cv.capsule((X(140), Y(230)), elbow, 42 * s, SUIT, outline=INK, ow=6 * s)
    cv.capsule(elbow, paw_r, 40 * s, SUIT, outline=INK, ow=6 * s)
    cv.capsule((paw_r[0] - 30 * s, paw_r[1] + 14 * s), paw_r, 41 * s, ORANGE)
    # paws (tan, with toe beans)
    for px, py, flip in ((paw_l[0], paw_l[1], -1), (paw_r[0], paw_r[1], 1)):
        cv.ellipse(px, py, 40 * s, 34 * s, FUR, outline=INK, ow=6 * s)
        cv.ellipse(px + flip * 6 * s, py + 8 * s, 17 * s, 12 * s, PINK)
        for dx in (-20, 0, 20):
            cv.ellipse(px + dx * s, py - 16 * s, 8 * s, 10 * s, PINK)

    # --- ears ---
    for side, tilt in ((-1, 0), (1, 14)):
        base = [(X(side * 52), Y(-92)), (X(side * 128), Y(-78)),
                (X(side * (150 + tilt)), Y(-196)), (X(side * 92), Y(-168)),
                (X(side * 58), Y(-140))]
        cv.poly(base, FUR, outline=INK, ow=7 * s)
        inner = [(X(side * 82), Y(-104)), (X(side * 118), Y(-100)),
                 (X(side * (132 + tilt)), Y(-168)), (X(side * 96), Y(-146))]
        cv.poly(inner, PINK)
        cv.poly([(X(side * 96), Y(-112)), (X(side * 114), Y(-110)),
                 (X(side * (122 + tilt)), Y(-150))], PINK_DK, 140)

    # --- head ---
    cv.ellipse(X(0), Y(0), 152 * s, 138 * s, FUR, outline=INK, ow=7 * s)
    cv.ellipse(X(-88), Y(-62), 62 * s, 52 * s, FUR_LT, 130)            # light
    # cheek fluff
    for side in (-1, 1):
        cv.ellipse(X(side * 118), Y(74), 40 * s, 46 * s, FUR)
    # white blaze + muzzle
    cv.poly([(X(-13), Y(-134)), (X(13), Y(-134)), (X(38), Y(-44)),
             (X(88), Y(48)), (X(60), Y(118)), (X(-60), Y(118)),
             (X(-88), Y(48)), (X(-38), Y(-44))], CREAM)
    cv.ellipse(X(0), Y(-128), 17 * s, 14 * s, CREAM)
    cv.ellipse(X(0), Y(74), 92 * s, 62 * s, CREAM)
    # blush
    cv.ellipse(X(-104), Y(52), 30 * s, 17 * s, BLUSH, 150)
    cv.ellipse(X(104), Y(52), 30 * s, 17 * s, BLUSH, 150)
    # brows (happy, raised)
    cv.arc(X(-60), Y(-66), 30 * s, 16 * s, math.pi * 1.15, math.pi * 1.85,
           6 * s, FUR_DK)
    cv.arc(X(60), Y(-66), 30 * s, 16 * s, math.pi * 1.15, math.pi * 1.85,
           6 * s, FUR_DK)
    # eyes, looking toward the noodles
    lx, ly = look
    for side in (-1, 1):
        ex, ey = X(side * 60), Y(-30)
        cv.ellipse(ex, ey, 21 * s, 27 * s, (40, 28, 34), outline=INK, ow=3.5 * s)
        cv.circle(ex + lx * 7 * s, ey + ly * 8 * s, 8 * s, (96, 58, 40))
        cv.circle(ex + lx * 7 * s, ey + ly * 8 * s, 4.5 * s, INK)
        cv.circle(ex - 6 * s + lx * 4 * s, ey - 11 * s, 6.5 * s, WHITE)
        cv.circle(ex + 8 * s, ey + 12 * s, 3.6 * s, WHITE, 220)
    # nose
    cv.ellipse(X(0), Y(38), 27 * s, 19 * s, NOSE, outline=INK, ow=3.5 * s)
    cv.ellipse(X(-9), Y(31), 9 * s, 5.5 * s, (150, 128, 138))
    cv.capsule((X(0), Y(56)), (X(0), Y(70)), 4 * s, INK)
    # open slurping mouth, offset toward the noodle side
    mx, my = X(26), Y(98)
    cv.ellipse(mx, my, 37 * s, 30 * s, MOUTH, outline=INK, ow=5 * s)
    cv.ellipse(mx, my + 15 * s, 25 * s, 14 * s, TONGUE)
    cv.ellipse(mx - 8 * s, my + 10 * s, 10 * s, 5 * s, (255, 176, 190))
    # happy cheek creases
    cv.arc(X(-72), Y(78), 26 * s, 18 * s, math.pi * .1, math.pi * .75, 4.5 * s, FUR_DK)
    cv.arc(X(96), Y(70), 24 * s, 16 * s, math.pi * .3, math.pi * .95, 4.5 * s, FUR_DK)

    # --- helmet bubble ---
    hr = 212 * s
    cv.circle(hx, Y(-6), hr, GLASS, 26)
    cv.circle(hx, Y(-6), hr, (0, 0, 0), 0)  # no-op keeps ordering clear
    # rim: draw as stroked arc circle
    cv.arc(hx, Y(-6), hr, hr, 0, math.pi * 2, 7 * s, (214, 242, 255), 235)
    cv.arc(hx, Y(-6), hr - 10 * s, hr - 10 * s, math.pi * 1.04, math.pi * 1.48,
           11 * s, (232, 248, 255))                  # big sheen
    cv.arc(hx, Y(-6), hr - 28 * s, hr - 28 * s, math.pi * 1.14, math.pi * 1.36,
           6 * s, WHITE)
    cv.arc(hx, Y(-6), hr - 14 * s, hr - 14 * s, math.pi * .08, math.pi * .34,
           8 * s, WHITE, 90)                         # lower-right bounce
    star(cv, X(-128), Y(-128), 17 * s, WHITE, 235)
    star(cv, X(150), Y(-70), 11 * s, WHITE, 200)
    # collar ring
    cv.ellipse(X(0), Y(196), 118 * s, 32 * s, METAL, outline=INK, ow=6 * s)
    cv.ellipse(X(0), Y(188), 118 * s, 28 * s, METAL_LT)
    cv.ellipse(X(0), Y(192), 92 * s, 21 * s, SUIT_SH)
    for dx in (-84, -42, 42, 84):
        cv.circle(X(dx), Y(202), 7.5 * s, ORANGE, outline=INK, ow=3 * s)
    return (mx, my)   # mouth position


def chopsticks(cv, paw, tip, s=1.0):
    """Two chopsticks from paw to noodle tip, tips slightly apart."""
    px, py = paw; tx, ty = tip
    dx, dy = tx - px, ty - py
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln, dx / ln
    for off, toff in ((-13, -7), (13, 9)):
        a = (px - dx * .32 + nx * off * s, py - dy * .32 + ny * off * s)
        b = (tx + nx * toff * s, ty + ny * toff * s)
        cv.capsule(a, b, 7.5 * s, WOOD, outline=WOOD_DK, ow=3 * s)
        cv.capsule(a, (a[0] + dx * .16, a[1] + dy * .16), 7.5 * s, CUP)


def glow(cv, x, y, r):
    for i in range(6, 0, -1):
        cv.circle(x, y, r * i / 6, (255, 196, 116), 13)


def floating_bits(cv, items):
    for kind, x, y, s in items:
        if kind == 'drop':
            droplet(cv, x, y, 13 * s)
        elif kind == 'drop2':
            droplet(cv, x, y, 9 * s, BROTH)
        elif kind == 'onion':
            cv.circle(x, y, 13 * s, GREEN_ON, outline=(46, 150, 62), ow=3.5 * s)
            cv.circle(x, y, 6 * s, (205, 255, 205))
        elif kind == 'naru':
            draw_naruto(cv, x, y, s)
        elif kind == 'egg':
            draw_egg(cv, x, y, s)
        elif kind == 'shrimp':
            draw_shrimp(cv, x, y, s)
        elif kind == 'star':
            star(cv, x, y, 14 * s, (255, 246, 200), 230)


def vignette(cv):
    for i in range(26):
        a = int(120 * (1 - i / 26))
        cv.rect(0, i * 2, W, 2, (8, 14, 32), a)
        cv.rect(0, H - i * 2 - 2, W, 2, (8, 14, 32), a)
        cv.rect(i * 2, 0, 2, H, (8, 14, 32), a)
        cv.rect(W - i * 2 - 2, 0, 2, H, (8, 14, 32), a)


# ---------- variants ----------

def scene_v1(cv):
    """Hero corgi right, Earth window left, noodle Saturn ring gag."""
    draw_wall(cv, WALL_TOP, WALL_BOT)
    draw_window(cv, 348, 372, 286, -38, 96, 218, seed=11)
    # warm glow behind corgi
    glow(cv, 620, 520, 340)

    hx, hy, s = 600, 364, 0.92
    paw_r = (788, 474)
    # back half of the orbiting noodle ring (behind helmet)
    cv.arc(hx, hy - 6 * s, 268 * s, 82 * s, math.pi * 1.02, math.pi * 1.98,
           9 * s, NOODLE, outline=NOODLE_DK, ow=3 * s, rot=-0.30)
    mouth = draw_corgi(cv, hx, hy, s, look=(1, -1), paw_r=paw_r,
                       paw_l=(376, 566))
    # front half of ring + narutomaki 'planet' riding it
    cv.arc(hx, hy - 6 * s, 268 * s, 82 * s, math.pi * .04, math.pi * .96,
           9 * s, NOODLE, outline=NOODLE_DK, ow=3 * s, rot=-0.30)
    draw_naruto(cv, 838, 292, 1.05)

    # bowl + lifted noodles + chopsticks
    bowl = (846, 752)
    tip = (846, 556)
    noodle_bundle(cv, tip[0], tip[1] + 6, bowl[0], bowl[1] - 6, 1.0)
    draw_bowl(cv, bowl[0], bowl[1], 1.02)
    chopsticks(cv, paw_r, tip, 1.0)
    # the slurp strand: chopstick bundle -> mouth, with a happy loop
    cv.bezier((tip[0] - 6, tip[1] + 26), (792, 452), (716, 486),
              (mouth[0] + 26, mouth[1] - 8), 6.5, NOODLE,
              outline=NOODLE_DK, ow=2.6)
    cv.bezier((tip[0] + 8, tip[1] + 40), (800, 486), (724, 514),
              (mouth[0] + 30, mouth[1] + 8), 5.5, NOODLE,
              outline=NOODLE_DK, ow=2.4)
    droplet(cv, 716, 452, 10)
    droplet(cv, 764, 500, 8, BROTH)

    floating_bits(cv, [
        ('drop', 150, 742, 1.1), ('onion', 238, 806, 1.0),
        ('egg', 128, 862, 0.95), ('drop2', 318, 884, 1.0),
        ('shrimp', 206, 668, 0.85), ('onion', 952, 300, 0.9),
        ('drop', 930, 884, 1.0), ('star', 512, 128, 1.0),
        ('drop2', 88, 560, 1.0), ('onion', 560, 916, 0.9),
        ('drop', 452, 852, 0.85),
    ])
    vignette(cv)


def scene_v2(cv):
    """Corgi left, huge Earth window right, escaping shrimp gag."""
    draw_wall(cv, (16, 52, 66), (30, 96, 110))
    draw_window(cv, 696, 348, 282, 30, 84, 224, seed=23)
    glow(cv, 372, 530, 330)

    hx, hy, s = 372, 376, 0.9
    paw_r = (618, 536)
    mouth = draw_corgi(cv, hx, hy, s, look=(1, -1), paw_r=paw_r,
                       paw_l=(140, 576))
    bowl = (668, 756)
    tip = (668, 562)
    noodle_bundle(cv, tip[0], tip[1] + 6, bowl[0], bowl[1] - 6, 1.0)
    draw_bowl(cv, bowl[0], bowl[1], 1.05)
    chopsticks(cv, paw_r, tip, 1.0)
    cv.bezier((tip[0] - 8, tip[1] + 24), (596, 452), (500, 492),
              (mouth[0] + 26, mouth[1] - 8), 6.5, NOODLE,
              outline=NOODLE_DK, ow=2.6)
    # escaping shrimp on a noodle lasso, top centre
    cv.bezier((tip[0], tip[1] - 4), (612, 420), (580, 320), (556, 238),
              5, NOODLE, outline=NOODLE_DK, ow=2.2)
    draw_shrimp(cv, 548, 206, 1.15, flip=-1)
    star(cv, 428, 196, 13, (255, 246, 200))
    floating_bits(cv, [
        ('drop', 884, 724, 1.1), ('onion', 946, 806, 1.0),
        ('naru', 902, 620, 1.0), ('drop2', 820, 884, 1.0),
        ('egg', 150, 856, 0.95), ('onion', 268, 916, 0.9),
        ('drop', 96, 330, 0.9), ('star', 150, 150, 1.0),
        ('drop2', 470, 884, 0.9), ('onion', 560, 150, 0.85),
    ])
    vignette(cv)


def scene_v3(cv):
    """Close-up: giant helmet face, bowl foreground, Earth arc behind."""
    draw_wall(cv, (34, 30, 72), (74, 58, 116))
    draw_window(cv, 512, 300, 330, 0, 130, 262, seed=37)
    glow(cv, 512, 520, 360)

    hx, hy, s = 478, 428, 1.08
    paw_r = (782, 612)
    # noodle stuck on the OUTSIDE of the helmet (gag), corgi eyes on it
    mouth = draw_corgi(cv, hx, hy, s, look=(1, -1), paw_r=paw_r,
                       paw_l=(196, 650))
    cv.bezier((648, 252), (706, 300), (668, 372), (712, 424),
              8, NOODLE, outline=NOODLE_DK, ow=3)
    draw_naruto(cv, 640, 240, 1.0)
    droplet(cv, 724, 452, 11)

    bowl = (796, 806)
    tip = (796, 636)
    noodle_bundle(cv, tip[0], tip[1] + 6, bowl[0], bowl[1] - 6, 0.95)
    draw_bowl(cv, bowl[0], bowl[1], 0.98)
    chopsticks(cv, paw_r, tip, 1.0)
    cv.bezier((tip[0] - 8, tip[1] + 24), (720, 540), (612, 566),
              (mouth[0] + 30, mouth[1] - 6), 6.5, NOODLE,
              outline=NOODLE_DK, ow=2.6)
    floating_bits(cv, [
        ('shrimp', 150, 820, 0.95), ('onion', 268, 916, 1.0),
        ('egg', 120, 700, 0.9), ('drop', 910, 500, 1.0),
        ('naru', 926, 380, 0.9), ('drop2', 380, 940, 0.9),
        ('star', 892, 150, 1.0), ('onion', 96, 470, 0.9),
    ])
    vignette(cv)


SCENES = {1: scene_v1, 2: scene_v2, 3: scene_v3}
FINAL_VARIANT = 1


def render(variant):
    cv = Canvas()
    SCENES[variant](cv)
    # 2x2 box downsample
    src = cv.px
    out = bytearray(W * H * 3)
    stride = SW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        for x in range(W):
            i = x * 6
            j = o + x * 3
            out[j]     = (src[r0 + i]     + src[r0 + i + 3] +
                          src[r1 + i]     + src[r1 + i + 3] + 2) >> 2
            out[j + 1] = (src[r0 + i + 1] + src[r0 + i + 4] +
                          src[r1 + i + 1] + src[r1 + i + 4] + 2) >> 2
            out[j + 2] = (src[r0 + i + 2] + src[r0 + i + 5] +
                          src[r1 + i + 2] + src[r1 + i + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    row = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * row:(y + 1) * row]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    variant = int(os.environ.get("CORGI_VARIANT", FINAL_VARIANT))
    out_path = os.environ.get("CORGI_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    size = write_png(out_path, render(variant))
    print(f"wrote {out_path} variant={variant} {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
