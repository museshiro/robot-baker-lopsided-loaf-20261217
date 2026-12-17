#!/usr/bin/env python3
"""A tiny flour-dusted kitchen robot proudly presents a lopsided sourdough.

Pure Python standard library. The scene is drawn procedurally at 2048x2048
(2x supersampling) and box-downscaled to a 1024x1024 PNG written with a
hand-rolled PNG encoder (zlib + struct), so it runs in an offline sandbox
with no third-party packages.
"""
import math
import os
import random
import struct
import zlib

W = 1024
SS = 2
S = W * SS


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(S * S * 3)

    # ---- low level -----------------------------------------------------
    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= S:
            return
        x0 = max(0, int(x0))
        x1 = min(S - 1, int(x1))
        if x1 < x0:
            return
        base = (y * S + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.buf[base:base + n * 3] = bytes(
                (clamp(color[0]), clamp(color[1]), clamp(color[2]))) * n
        else:
            ia = 1.0 - alpha
            r, g, b = color[0] * alpha, color[1] * alpha, color[2] * alpha
            buf = self.buf
            for i in range(base, base + n * 3, 3):
                buf[i] = clamp(buf[i] * ia + r)
                buf[i + 1] = clamp(buf[i + 1] * ia + g)
                buf[i + 2] = clamp(buf[i + 2] * ia + b)

    # ---- shapes (coordinates in 1024-space) ----------------------------
    def rect(self, x, y, w, h, color, alpha=1.0):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, color, alpha)

    def vgrad(self, x, y, w, h, top, bottom):
        rows = int(h * SS)
        for i in range(rows):
            self.span(int(y * SS) + i, x * SS, (x + w) * SS - 1,
                      lerp(top, bottom, i / max(1, rows - 1)))

    def rrect(self, x, y, w, h, rad, color, alpha=1.0, top=None, bottom=None):
        y0, y1 = int(y * SS), int((y + h) * SS)
        for yy in range(y0, y1):
            fy = yy / SS
            dy = 0.0
            if fy < y + rad:
                dy = (y + rad) - fy
            elif fy > y + h - rad:
                dy = fy - (y + h - rad)
            inset = rad - math.sqrt(max(0.0, rad * rad - dy * dy)) if dy else 0.0
            c = color
            if top is not None:
                c = lerp(top, bottom, (yy - y0) / max(1, y1 - y0 - 1))
            self.span(yy, (x + inset) * SS, (x + w - inset) * SS - 1, c, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0,
                top=None, bottom=None, left=None, right=None):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(max(0, y0), min(S, y1 + 1)):
            fy = (yy / SS - cy) / ry
            if abs(fy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - fy * fy)
            if top is not None:
                c = lerp(top, bottom, (fy + 1) / 2)
                self.span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, c, alpha)
            elif left is not None:
                steps = 24
                for k in range(steps):
                    t0, t1 = k / steps, (k + 1) / steps
                    self.span(yy, (cx - dx + 2 * dx * t0) * SS,
                              (cx - dx + 2 * dx * t1) * SS - 1,
                              lerp(left, right, (t0 + t1) / 2), alpha)
            else:
                self.span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ring(self, cx, cy, rx, ry, thick, color, alpha=1.0):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        irx, iry = rx - thick, ry - thick
        for yy in range(max(0, y0), min(S, y1 + 1)):
            fy = (yy / SS - cy) / ry
            if abs(fy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - fy * fy)
            ify = (yy / SS - cy) / iry if iry > 0 else 2.0
            if abs(ify) < 1.0:
                idx = irx * math.sqrt(1.0 - ify * ify)
                self.span(yy, (cx - dx) * SS, (cx - idx) * SS - 1, color, alpha)
                self.span(yy, (cx + idx) * SS, (cx + dx) * SS - 1, color, alpha)
            else:
                self.span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, color, alpha)

    def poly(self, pts, color, alpha=1.0, top=None, bottom=None):
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for yy in range(max(0, y0), min(S, y1 + 1)):
            fy = yy / SS
            xs = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= fy < yy2) or (yy2 <= fy < yy1):
                    xs.append(x1 + (fy - yy1) / (yy2 - yy1) * (x2 - x1))
            xs.sort()
            c = color
            if top is not None:
                t = (fy - min(ys)) / max(1.0, max(ys) - min(ys))
                c = lerp(top, bottom, t)
            for k in range(0, len(xs) - 1, 2):
                self.span(yy, xs[k] * SS, xs[k + 1] * SS - 1, c, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * 1.5))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color, alpha)

    def curve(self, p0, p1, p2, width, color, alpha=1.0):
        steps = 60
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.circle(x, y, width / 2, color, alpha)

    def blob(self, cx, cy, rx, ry, color, alpha=1.0, wobble=0.12, seed=1,
             top=None, bottom=None, squash_top=1.0):
        rnd = random.Random(seed)
        phases = [rnd.uniform(0, 6.28) for _ in range(4)]
        pts = []
        for i in range(72):
            a = i / 72 * 2 * math.pi
            w = 1.0 + wobble * (0.5 * math.sin(3 * a + phases[0]) +
                                0.3 * math.sin(5 * a + phases[1]) +
                                0.2 * math.sin(8 * a + phases[2]))
            x = cx + rx * w * math.cos(a)
            y = cy + ry * w * math.sin(a)
            if math.sin(a) < 0:
                y = cy + (y - cy) * squash_top
            pts.append((x, y))
        self.poly(pts, color, alpha, top=top, bottom=bottom)
        return pts

    def heart(self, cx, cy, size, color, alpha=1.0):
        pts = []
        for i in range(48):
            t = i / 48 * 2 * math.pi
            x = 16 * math.sin(t) ** 3
            y = (13 * math.cos(t) - 5 * math.cos(2 * t)
                 - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((cx + x * size / 16, cy - y * size / 16))
        self.poly(pts, color, alpha)

    def soft_shadow(self, cx, cy, rx, ry, strength=0.28):
        for i in range(7, 0, -1):
            self.ellipse(cx, cy, rx * (0.72 + 0.045 * i),
                         ry * (0.72 + 0.045 * i), (60, 32, 18),
                         alpha=strength / 7)


# Palette
CREAM = (250, 238, 214)
ENAMEL_HI = (255, 250, 238)
ENAMEL_LO = (226, 205, 176)
TEAL = (43, 140, 140)
TEAL_D = (24, 92, 102)
SCREEN = (26, 48, 58)
SCREEN_HI = (44, 78, 90)
RED = (190, 64, 48)
RED_D = (146, 42, 34)
BREAD_HI = (238, 178, 96)
BREAD_MID = (205, 128, 58)
BREAD_LO = (150, 84, 36)
CRUST_D = (116, 60, 26)
WOOD = (150, 98, 58)
WOOD_D = (112, 70, 40)
FLOUR = (255, 252, 244)


def draw(cv):
    rnd = random.Random(20261217)

    # ---------- kitchen background ----------
    cv.vgrad(0, 0, 1024, 1024, (250, 230, 196), (233, 190, 142))
    # subtle wall tiles
    for ty in range(60, 820, 92):
        cv.rect(0, ty, 1024, 3, (255, 244, 220), alpha=0.20)
    for tx in range(40, 1024, 128):
        cv.rect(tx, 0, 3, 820, (255, 244, 220), alpha=0.12)
    # warm glow behind robot
    for i in range(10, 0, -1):
        cv.ellipse(512, 470, 120 + i * 46, 110 + i * 42,
                   (255, 240, 205), alpha=0.05)

    # arched window, left, morning light
    cv.rrect(64, 96, 252, 404, 126, WOOD_D)
    cv.rrect(82, 114, 216, 368, 108, (190, 224, 232),
             top=(214, 238, 244), bottom=(252, 230, 178))
    cv.circle(150, 196, 40, (255, 214, 110))
    cv.circle(150, 196, 56, (255, 224, 140), alpha=0.35)
    cv.ellipse(155, 445, 60, 32, (150, 196, 150))
    cv.ellipse(245, 452, 46, 26, (128, 182, 140))
    cv.rect(182, 120, 12, 362, WOOD_D)
    cv.rect(82, 300, 216, 12, WOOD_D)
    # curtains
    cv.poly([(82, 118), (140, 118), (118, 330), (84, 360)], (206, 96, 78))
    cv.poly([(298, 118), (244, 118), (264, 330), (296, 360)], (206, 96, 78))
    cv.poly([(96, 130), (118, 130), (106, 320), (92, 330)], (232, 130, 108),
            alpha=0.8)
    cv.line(104, 140, 100, 330, 5, (168, 70, 58), alpha=0.7)
    cv.line(276, 140, 280, 330, 5, (168, 70, 58), alpha=0.7)
    cv.circle(104, 322, 10, (255, 205, 96))
    cv.circle(276, 322, 10, (255, 205, 96))
    # light shaft
    cv.poly([(300, 180), (560, 560), (430, 640), (210, 330)],
            (255, 240, 190), alpha=0.10)

    # shelf with jars, right
    cv.rect(716, 252, 262, 16, WOOD_D)
    cv.rect(716, 252, 262, 6, WOOD)
    cv.poly([(736, 268), (756, 268), (736, 300)], WOOD_D)
    cv.poly([(940, 268), (960, 268), (960, 300)], WOOD_D)
    jars = [(742, 196, 52, 56, (240, 200, 120)), (806, 182, 58, 70, (214, 120, 92)),
            (876, 200, 48, 52, (150, 196, 178)), (932, 188, 42, 64, (244, 226, 190))]
    for jx, jy, jw, jh, jc in jars:
        cv.rrect(jx, jy, jw, jh, 10, jc)
        cv.rrect(jx + 4, jy + 6, jw * 0.32, jh - 14, 8, (255, 255, 255), alpha=0.35)
        cv.rrect(jx - 3, jy - 12, jw + 6, 14, 6, WOOD_D)
    # hanging utensils
    for ux in (760, 820, 880):
        cv.line(ux, 300, ux, 348, 6, (120, 96, 74))
    cv.ellipse(760, 368, 20, 26, (170, 178, 186))
    cv.rrect(802, 348, 36, 44, 8, (196, 150, 96))
    cv.circle(880, 366, 22, (170, 178, 186))
    cv.circle(880, 366, 14, (196, 204, 210))

    # bunting across the top
    cv.curve((330, 40), (512, 108), (700, 40), 4, (150, 104, 72))
    bunt = [(392, 66, TEAL), (452, 80, RED), (512, 86, (240, 178, 84)),
            (572, 80, TEAL), (632, 66, RED)]
    for bx, by, bc in bunt:
        cv.poly([(bx - 24, by), (bx + 24, by), (bx, by + 44)], bc)

    # ---------- table ----------
    cv.vgrad(0, 842, 1024, 182, (172, 116, 68), (124, 80, 46))
    cv.rect(0, 842, 1024, 14, (196, 140, 88))
    for px in range(0, 1024, 170):
        cv.rect(px, 856, 4, 168, WOOD_D, alpha=0.45)
    for i in range(46):
        gx, gy = rnd.uniform(0, 1024), rnd.uniform(862, 1010)
        cv.line(gx, gy, gx + rnd.uniform(30, 90), gy + rnd.uniform(-3, 3),
                3, WOOD_D, alpha=0.25)

    # ---------- robot body (behind loaf) ----------
    cv.soft_shadow(512, 862, 300, 42, 0.32)
    # torso
    cv.ellipse(512, 648, 218, 238, ENAMEL_LO, top=ENAMEL_HI, bottom=(214, 190, 158))
    cv.ellipse(512, 648, 218, 238, (0, 0, 0), alpha=0.0)
    cv.ring(512, 648, 218, 238, 7, (196, 168, 132), alpha=0.55)
    # belly shading + rim light
    cv.ellipse(640, 680, 92, 190, (206, 178, 142), alpha=0.35)
    cv.ellipse(392, 600, 60, 170, (255, 255, 248), alpha=0.5)
    # small chest light peeking over the loaf slope
    cv.circle(512, 452, 13, TEAL_D)
    cv.circle(512, 452, 8, (130, 230, 170))
    cv.circle(512, 452, 16, (130, 230, 170), alpha=0.25)
    # apron straps
    cv.line(392, 486, 430, 700, 30, (120, 178, 178))
    cv.line(632, 486, 594, 700, 30, (120, 178, 178))
    cv.line(392, 486, 430, 700, 30, (0, 0, 0), alpha=0.0)

    # arms reaching out to the tray (drawn before mitts/tray)
    for side in (-1, 1):
        sx, sy = 512 + side * 188, 540
        ex, ey = 512 + side * 300, 652
        cv.curve((sx, sy), (512 + side * 288, 560), (ex, ey), 58, TEAL_D)
        cv.curve((sx, sy), (512 + side * 288, 560), (ex, ey), 44, TEAL)
        cv.curve((sx - side * 6, sy - 14), (512 + side * 280, 540),
                 (ex - side * 8, ey - 16), 14, (110, 200, 196), alpha=0.8)
        cv.circle(sx, sy, 40, TEAL_D)
        cv.circle(sx, sy, 30, TEAL)
        cv.circle(sx - 8, sy - 10, 11, (140, 220, 214), alpha=0.9)

    # neck
    cv.rrect(472, 404, 80, 52, 14, TEAL_D)
    for i in range(3):
        cv.rect(478, 414 + i * 14, 68, 6, (16, 66, 76))

    # ---------- head ----------
    # antenna
    cv.line(512, 150, 512, 96, 10, TEAL_D)
    cv.circle(512, 84, 30, (255, 196, 84), alpha=0.30)
    cv.circle(512, 84, 19, (255, 205, 96))
    cv.circle(505, 77, 7, (255, 246, 214))
    # ear caps
    for side in (-1, 1):
        cv.ellipse(512 + side * 178, 292, 34, 52, TEAL_D)
        cv.ellipse(512 + side * 182, 292, 24, 40, TEAL)
        cv.circle(512 + side * 186, 292, 12, (255, 205, 96))
    # dome
    cv.ellipse(512, 288, 182, 158, ENAMEL_LO, left=ENAMEL_HI, right=(216, 192, 158))
    cv.ring(512, 288, 182, 158, 6, (198, 170, 134), alpha=0.6)
    cv.ellipse(430, 196, 86, 44, (255, 255, 255), alpha=0.55)
    # rivets
    for a in range(0, 360, 45):
        rx = 512 + 166 * math.cos(math.radians(a))
        ry = 288 + 142 * math.sin(math.radians(a))
        if ry < 420:
            cv.circle(rx, ry, 5, (178, 150, 112))
    # face screen
    cv.ellipse(512, 300, 142, 118, SCREEN, top=SCREEN_HI, bottom=(18, 36, 46))
    cv.ring(512, 300, 142, 118, 5, (90, 150, 158), alpha=0.8)
    cv.ellipse(452, 232, 62, 30, (255, 255, 255), alpha=0.16)
    # eyes: big, sparkling, glancing proudly down at the loaf
    for side in (-1, 1):
        ex = 512 + side * 56
        cv.ellipse(ex, 292, 34, 44, (255, 255, 255))
        cv.ellipse(ex, 300, 21, 29, (34, 60, 72))
        cv.ellipse(ex, 306, 12, 17, (12, 24, 32))
        cv.circle(ex - 8, 288, 8, (255, 255, 255))
        cv.circle(ex + 9, 314, 4.5, (255, 255, 255))
        # happy raised brow
        cv.curve((ex - 30, 238), (ex, 222), (ex + 30, 238), 9, (160, 226, 220))
        # lashes
        cv.line(ex + side * 30, 262, ex + side * 44, 250, 7, (160, 226, 220))
    # blush cheeks
    for side in (-1, 1):
        cv.ellipse(512 + side * 104, 348, 30, 17, (255, 140, 130), alpha=0.75)
        cv.ellipse(512 + side * 104, 344, 20, 10, (255, 170, 158), alpha=0.8)
    # proud little open smile
    cv.poly([(478, 356), (546, 356), (536, 392), (488, 392)], (120, 44, 44))
    cv.ellipse(512, 388, 24, 12, (232, 120, 120))
    cv.rrect(484, 356, 56, 12, 5, (255, 255, 255))
    cv.curve((478, 356), (512, 348), (546, 356), 7, (160, 226, 220))
    # sweat / effort drop flying off
    cv.poly([(706, 150), (724, 186), (688, 186)], (140, 210, 240))
    cv.circle(706, 184, 18, (140, 210, 240))
    cv.circle(699, 178, 6, (230, 248, 255))

    # flour dust on the dome rim only (never over the face screen)
    for i in range(20):
        a = rnd.uniform(-2.9, -0.25)
        rr = rnd.uniform(0.86, 1.0)
        fx = 512 + 182 * rr * math.cos(a)
        fy = 288 + 158 * rr * math.sin(a)
        cv.blob(fx, fy, rnd.uniform(8, 20), rnd.uniform(5, 10),
                FLOUR, alpha=rnd.uniform(0.35, 0.65), wobble=0.3, seed=100 + i)
    cv.blob(402, 162, 40, 18, FLOUR, alpha=0.8, wobble=0.28, seed=7)
    cv.blob(624, 182, 30, 14, FLOUR, alpha=0.65, wobble=0.3, seed=8)
    cv.blob(512, 140, 34, 13, FLOUR, alpha=0.7, wobble=0.3, seed=9)

    # ---------- apron front (below tray line, drawn before tray) ------
    cv.poly([(404, 700), (620, 700), (648, 856), (376, 856)],
            (146, 200, 196), top=(170, 218, 212), bottom=(118, 178, 174))
    cv.poly([(404, 700), (620, 700), (628, 756), (396, 756)],
            (255, 255, 255), alpha=0.14)
    # pocket + heart stitch
    cv.rrect(462, 772, 100, 66, 12, (108, 166, 162))
    cv.rrect(462, 772, 100, 66, 12, (0, 0, 0), alpha=0.0)
    cv.heart(512, 800, 20, (255, 240, 220), alpha=0.9)
    # flour handprint on apron
    cv.blob(424, 818, 23, 24, FLOUR, alpha=0.7, wobble=0.35, seed=21)
    for fx, fy in [(398, 792), (412, 780), (428, 776), (444, 782), (456, 796)]:
        cv.ellipse(fx, fy, 6.5, 12, FLOUR, alpha=0.7)

    # ---------- THE LOPSIDED LOAF ----------
    # shadow on tray
    cv.soft_shadow(512, 700, 270, 30, 0.35)
    # main loaf silhouette: tall leaning tower on the left, deflated right
    loaf = [
        (286, 688), (272, 620), (282, 540), (306, 470), (344, 424),
        (398, 398), (452, 398), (496, 424), (524, 470), (548, 512),
        (596, 540), (664, 548), (722, 584), (748, 640), (740, 688),
    ]
    outline = [(512 + (x - 512) * 1.022, 560 + (y - 560) * 1.03)
               for x, y in loaf]
    cv.poly(outline, CRUST_D, alpha=0.85)
    cv.poly(loaf, BREAD_MID, top=BREAD_HI, bottom=BREAD_LO)
    # crust shading: dark base + right side
    cv.poly([(286, 688), (740, 688), (748, 640), (700, 652), (560, 664),
             (400, 662), (300, 650)], CRUST_D, alpha=0.45)
    cv.poly([(596, 540), (664, 548), (722, 584), (748, 640), (740, 688),
             (660, 688), (640, 610)], (140, 78, 34), alpha=0.35)
    # golden highlight on the tower
    cv.blob(392, 478, 66, 92, (252, 206, 130), alpha=0.55, wobble=0.18, seed=31)
    cv.blob(360, 440, 34, 52, (255, 226, 164), alpha=0.6, wobble=0.2, seed=32)
    # deflated sag wrinkle lines on the right
    cv.curve((600, 566), (664, 560), (716, 600), 7, CRUST_D, alpha=0.5)
    cv.curve((612, 606), (668, 604), (714, 634), 6, CRUST_D, alpha=0.45)
    # scoring slashes (pale, opened)
    for (x1, y1, x2, y2) in [(340, 470, 452, 428), (352, 540, 470, 500),
                             (372, 610, 486, 574)]:
        cv.curve((x1, y1), ((x1 + x2) / 2, (y1 + y2) / 2 - 16), (x2, y2),
                 17, (146, 84, 38), alpha=0.85)
        cv.curve((x1, y1 - 3), ((x1 + x2) / 2, (y1 + y2) / 2 - 19),
                 (x2, y2 - 3), 11, (250, 224, 176))
    # small slash on the saggy side
    cv.curve((620, 584), (656, 574), (692, 590), 12, (146, 84, 38), alpha=0.8)
    cv.curve((622, 581), (656, 571), (690, 587), 7, (250, 224, 176))
    # flour dusting + crust speckles
    for i in range(40):
        fx = rnd.uniform(320, 700)
        fy = rnd.uniform(420, 660)
        if fy > 560 and fx < 560:
            continue
        cv.blob(fx, fy, rnd.uniform(8, 26), rnd.uniform(4, 10),
                FLOUR, alpha=rnd.uniform(0.18, 0.5), wobble=0.35, seed=200 + i)
    for i in range(90):
        fx, fy = rnd.uniform(300, 730), rnd.uniform(420, 680)
        cv.circle(fx, fy, rnd.uniform(1.6, 3.6), CRUST_D,
                  alpha=rnd.uniform(0.2, 0.5))
    # a few crumbs escaping
    for cx, cy, cr in [(262, 700, 9), (764, 696, 8), (736, 716, 6), (292, 718, 6)]:
        cv.blob(cx, cy, cr, cr * 0.75, BREAD_MID, wobble=0.3, seed=int(cx))

    # soft steam puffs rising off the crust, ending in tiny hearts
    for (sx, sy, flip) in [(322, 452, -1), (690, 560, 1)]:
        for k in range(7):
            t = k / 6
            px = sx + flip * 20 * math.sin(t * 3.4)
            py = sy - 88 * t
            cv.circle(px, py, 9 + 13 * t, (255, 255, 255),
                      alpha=0.34 - 0.16 * t)
    cv.heart(306, 340, 15, (255, 150, 150), alpha=0.9)
    cv.heart(700, 452, 13, (255, 150, 150), alpha=0.85)

    # ---------- tray + oven mitts ----------
    cv.poly([(196, 692), (828, 692), (792, 734), (232, 734)],
            (120, 128, 138), top=(176, 186, 196), bottom=(96, 104, 116))
    cv.rect(196, 688, 632, 10, (210, 218, 226))
    cv.rect(232, 728, 560, 8, (70, 78, 90), alpha=0.7)
    for side in (-1, 1):
        mx, my = 512 + side * 316, 688
        # oversized mitt gripping the tray end
        cv.ellipse(mx, my, 58, 66, RED_D)
        cv.ellipse(mx - side * 6, my - 8, 50, 58, RED, top=(214, 92, 72),
                   bottom=RED_D)
        # thumb bump
        cv.ellipse(mx - side * 52, my - 26, 24, 34, RED)
        cv.ellipse(mx - side * 56, my - 34, 14, 20, (224, 110, 88), alpha=0.8)
        # cuff tucked under the mitt
        cv.rrect(mx + side * 8 - 28, my + 30, 56, 30, 10, (250, 238, 214))
        cv.rrect(mx + side * 8 - 28, my + 30, 56, 10, 5, (226, 205, 176))
        # quilt stitching
        for q in range(-2, 3):
            cv.line(mx - 34, my + q * 22, mx + 34, my + q * 22 - 18,
                    4, RED_D, alpha=0.55)
        # flour on mitts
        cv.blob(mx - 12, my - 30, 26, 16, FLOUR, alpha=0.7, wobble=0.3,
                seed=50 + side)
        cv.blob(mx + 18, my + 6, 18, 12, FLOUR, alpha=0.55, wobble=0.3,
                seed=60 + side)

    # ---------- table props ----------
    # mixing bowl, left
    cv.soft_shadow(140, 900, 96, 18, 0.3)
    cv.poly([(58, 842), (222, 842), (196, 900), (84, 900)],
            TEAL, top=(84, 176, 176), bottom=TEAL_D)
    cv.ellipse(140, 842, 82, 18, (250, 240, 222))
    cv.ellipse(140, 840, 66, 13, (252, 246, 232))
    cv.blob(122, 834, 30, 12, FLOUR, alpha=0.95, wobble=0.25, seed=71)
    cv.line(178, 838, 224, 786, 11, WOOD)
    cv.ellipse(228, 782, 13, 18, (196, 150, 96))
    # flour sack, right, spilling
    cv.soft_shadow(884, 908, 92, 18, 0.3)
    cv.poly([(816, 908), (822, 812), (852, 782), (916, 782), (946, 812),
             (952, 908)], (238, 222, 192), top=(250, 240, 216),
            bottom=(216, 192, 156))
    cv.poly([(852, 782), (916, 782), (902, 812), (866, 812)], (226, 204, 168))
    cv.ellipse(884, 788, 30, 12, FLOUR)
    cv.heart(884, 856, 22, (206, 120, 92), alpha=0.85)
    cv.blob(806, 916, 52, 14, FLOUR, alpha=0.9, wobble=0.3, seed=73)
    cv.blob(962, 922, 40, 12, FLOUR, alpha=0.85, wobble=0.3, seed=74)
    # rolling pin, front
    cv.soft_shadow(512, 962, 210, 20, 0.28)
    cv.rrect(372, 926, 280, 44, 22, (214, 170, 116),
            top=(232, 192, 140), bottom=(190, 144, 92))
    cv.rrect(316, 938, 62, 20, 10, WOOD_D)
    cv.rrect(646, 938, 62, 20, 10, WOOD_D)
    cv.blob(470, 940, 60, 12, FLOUR, alpha=0.5, wobble=0.3, seed=75)
    # scattered flour + sparkles
    for i in range(60):
        cv.circle(rnd.uniform(20, 1004), rnd.uniform(856, 1010),
                  rnd.uniform(1.5, 4), FLOUR, alpha=rnd.uniform(0.25, 0.7))
    for sx, sy, sr in [(262, 250, 13), (772, 430, 11), (206, 560, 10),
                       (820, 600, 12), (646, 140, 10)]:
        cv.poly([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28),
                 (sx + sr, sy), (sx + sr * 0.28, sy + sr * 0.28),
                 (sx, sy + sr), (sx - sr * 0.28, sy + sr * 0.28),
                 (sx - sr, sy), (sx - sr * 0.28, sy - sr * 0.28)],
                (255, 226, 150), alpha=0.95)

    # vignette
    for i in range(26):
        a = 0.012
        cv.rect(0, i * 2, 1024, 2, (90, 50, 30), alpha=a * (26 - i) / 26)
        cv.rect(0, 1024 - i * 2 - 2, 1024, 2, (90, 50, 30),
                alpha=a * (26 - i) / 26)
        cv.rect(i * 2, 0, 2, 1024, (90, 50, 30), alpha=a * (26 - i) / 26)
        cv.rect(1024 - i * 2 - 2, 0, 2, 1024, (90, 50, 30),
                alpha=a * (26 - i) / 26)
    # gentle grain
    for i in range(2600):
        gx, gy = rnd.uniform(0, 1024), rnd.uniform(0, 1024)
        c = (255, 250, 240) if rnd.random() < 0.5 else (90, 56, 34)
        cv.circle(gx, gy, rnd.uniform(0.8, 1.8), c, alpha=0.05)


def downscale(buf):
    out = bytearray(W * W * 3)
    for y in range(W):
        r0 = (2 * y) * S * 3
        r1 = (2 * y + 1) * S * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return out


def encode_png(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    cv = Canvas()
    draw(cv)
    png = encode_png(downscale(cv.buf))
    try:
        os.makedirs("/output", exist_ok=True)
        with open("/output/entry.png", "wb") as f:
            f.write(png)
    except Exception:
        try:
            with open("entry.png", "wb") as f:
                f.write(png)
        except Exception:
            pass


if __name__ == "__main__":
    main()
