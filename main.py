#!/usr/bin/env python3
"""One Image: A Friendly Robot Trying to Bake Bread.

A tiny, earnest kitchen robot dusted in flour, proudly holding a
hilariously lopsided loaf of sourdough bread. Everything is drawn with a
pure-stdlib software rasterizer (no third-party packages, no network):
shapes are rendered on a 2x supersampled canvas and box-downsampled to a
1024x1024 PNG written to /output/entry.png.
"""

import math
import os
import sys
import zlib

OUT_DIR = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
SS = 2  # supersample factor
W = 1024 * SS
H = 1024 * SS


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)

    def blend_span(self, y, x0, x1, rgb, a):
        """Blend rgb with coverage a (0..1) over [x0, x1) on row y."""
        if y < 0 or y >= self.h or x1 <= 0 or x0 >= self.w:
            return
        x0 = max(0, x0)
        x1 = min(self.w, x1)
        if x0 >= x1:
            return
        base = y * self.w * 3 + x0 * 3
        r, g, b = rgb
        n = x1 - x0
        if a >= 1.0:
            self.buf[base:base + n * 3] = bytes((r, g, b)) * n
            return
        ai = int(a * 256)
        inv = 256 - ai
        seg = self.buf[base:base + n * 3]
        out = bytearray(seg)
        for i in range(n):
            j = i * 3
            out[j] = (seg[j] * inv + r * ai) >> 8
            out[j + 1] = (seg[j + 1] * inv + g * ai) >> 8
            out[j + 2] = (seg[j + 2] * inv + b * ai) >> 8
        self.buf[base:base + n * 3] = out


def _span_ends(rx, rx2, dy2, ry2):
    """Half width of ellipse at vertical offset dy (returns 0 outside)."""
    if dy2 >= ry2:
        return 0.0
    return rx * (1.0 - dy2 / ry2) ** 0.5


def ellipse(cv, cx, cy, rx, ry, color, alpha=1.0, grad=None):
    """Fill an axis-aligned ellipse. grad(x,y)->rgb overrides color."""
    rx2 = rx * rx
    ry2 = ry * ry
    y0 = int(cy - ry) - 1
    y1 = int(cy + ry) + 2
    for y in range(y0, y1):
        dy = y + 0.5 - cy
        dy2 = dy * dy
        hw = _span_ends(rx, rx2, dy2, ry2)
        if hw <= 0:
            continue
        x0 = cx - hw
        x1 = cx + hw
        ix0 = int(x0)
        ix1 = int(x1)
        c = color
        if grad is not None:
            yy = min(H - 1, max(0, y))
            c = grad(0, yy)
            cv.blend_span(y, ix0, ix1, c, alpha)
        else:
            # soft edges: partial coverage on the border pixels
            cv.blend_span(y, ix0 + 1, ix1 - 1, c, alpha)
            for x in (ix0, ix1):
                t = min(1.0, max(0.0, 1.0 - abs((x + 0.5) - (x0 if x == ix0 else x1))))
                cv.blend_span(y, x, x + 1, c, alpha * t)
            cv.blend_span(y, ix0, ix0 + 1, c, alpha * 0.5)
            cv.blend_span(y, ix1 - 1, ix1, c, alpha * 0.5)


def poly_fill(cv, pts, color, alpha=1.0, grad=None):
    """Scanline fill of a polygon with 1px feathered edges."""
    ys = [p[1] for p in pts]
    y0 = int(min(ys))
    y1 = int(max(ys)) + 1
    n = len(pts)
    for y in range(y0, y1):
        cyv = y + 0.5
        xs = []
        for i in range(n):
            x1p, y1p = pts[i]
            x2p, y2p = pts[(i + 1) % n]
            if (y1p <= cyv < y2p) or (y2p <= cyv < y1p):
                t = (cyv - y1p) / (y2p - y1p)
                xs.append(x1p + t * (x2p - x1p))
        if not xs:
            continue
        xs.sort()
        c = grad(0, y) if grad else color
        for k in range(0, len(xs) - 1, 2):
            a, b = xs[k], xs[k + 1]
            cv.blend_span(y, int(a) + 1, int(b), c, alpha)
            cv.blend_span(y, int(a), int(a) + 1, c, alpha * 0.5)
            cv.blend_span(y, int(b), int(b) + 1, c, alpha * 0.5)


def arc_pts(cx, cy, rx, ry, a0, a1, n=24):
    import math
    out = []
    for i in range(n + 1):
        t = a0 + (a1 - a0) * i / n
        out.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    return out


def rot_pts(pts, cx, cy, ang):
    import math
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        out.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    return out


def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def vgrad(top, bottom):
    def g(x, y):
        return lerp(top, bottom, y / (H - 1))
    return g


def main():
    cv = Canvas(W, H)
    S = SS

    # ---------------- background: muted teal kitchen ----------------
    wall = vgrad((116, 156, 158), (92, 128, 132))
    for y in range(H):
        cv.blend_span(y, 0, W, wall(0, y), 1.0)

    # warm spotlight glow behind the robot
    for i in range(10):
        rx = 720 - i * 36
        ellipse(cv, 1024, 1120, rx, rx * 0.95, (255, 216, 156), 0.035)

    # simple back wall props (kept dim so the robot owns the stage)
    poly_fill(cv, [(70, 360), (560, 360), (560, 404), (70, 404)], (62, 92, 96), 1.0)
    poly_fill(cv, [(230, 220), (350, 220), (356, 360), (224, 360)], (210, 206, 210), 1.0)
    ellipse(cv, 290, 218, 62, 20, (188, 184, 192), 1.0)
    poly_fill(cv, [(262, 196), (318, 196), (318, 220), (262, 220)], (150, 112, 86), 1.0)
    poly_fill(cv, [(238, 272), (342, 272), (344, 310), (236, 310)], (236, 232, 224), 1.0)
    poly_fill(cv, [(430, 300), (524, 226), (542, 250), (448, 324)], (172, 128, 96), 1.0)
    for ux in (1470, 1544, 1618):
        poly_fill(cv, [(ux - 6, 130), (ux + 6, 130), (ux + 6, 320), (ux - 6, 320)], (66, 96, 100), 1.0)
        ellipse(cv, ux, 352, 40, 50, (66, 96, 100), 1.0)
    poly_fill(cv, [(1400, 112), (1700, 112), (1700, 132), (1400, 132)], (58, 88, 92), 1.0)

    # ---------------- counter ----------------
    counter_top = 1600
    poly_fill(cv, [(0, counter_top), (W, counter_top), (W, H), (0, H)], (156, 100, 68), 1.0)
    poly_fill(cv, [(0, counter_top), (W, counter_top), (W, counter_top + 56), (0, counter_top + 56)], (186, 126, 88), 1.0)
    for py in range(counter_top + 130, H, 150):
        poly_fill(cv, [(0, py), (W, py), (W, py + 10), (0, py + 10)], (130, 82, 56), 0.8)
    ellipse(cv, 1024, 1630, 470, 78, (92, 54, 38), 0.45)

    # ---------------- outline + fill helpers for the flat look ----------------
    OUT = (46, 54, 70)  # deep slate outline

    def o_ellipse(cx, cy, rx, ry, fill, extra=0):
        ellipse(cv, cx, cy, rx + 14, ry + 14, OUT, 1.0)
        ellipse(cv, cx, cy, rx, ry, fill, 1.0)

    def o_poly(pts, fill, grow=16):
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        grown = [(x + (14 if x > cx else -14), y + (14 if y > cy else -14)) for x, y in pts]
        poly_fill(cv, grown, OUT, 1.0)
        poly_fill(cv, pts, fill, 1.0)

    # ---------------- oven with warm glow (right side) ----------------
    for i in range(12):
        ellipse(cv, 1800, 1180, 620 - i * 40, 560 - i * 36, (255, 190, 120), 0.03)
    # oven body
    poly_fill(cv, [(1580, 900), (2010, 900), (2020, 1660), (1570, 1660)], (96, 74, 78), 1.0)
    poly_fill(cv, [(1608, 928), (1982, 928), (1990, 1620), (1600, 1620)], (118, 92, 96), 1.0)
    # control panel with knobs
    poly_fill(cv, [(1608, 928), (1982, 928), (1982, 1010), (1608, 1010)], (84, 64, 70), 1.0)
    for kx in (1680, 1760, 1840):
        ellipse(cv, kx, 968, 24, 24, (232, 120, 96), 1.0)
        ellipse(cv, kx - 6, 962, 9, 9, (255, 190, 150), 0.9)
    # window: warm glowing chamber with mini loaves baking
    poly_fill(cv, [(1660, 1080), (1930, 1080), (1930, 1400), (1660, 1400)], (60, 40, 42), 1.0)
    def oven_glow(x, y):
        t = max(0.0, min(1.0, (y - 1090) / 300))
        return lerp((255, 214, 130), (216, 108, 52), t ** 0.7)
    poly_fill(cv, [(1678, 1098), (1912, 1098), (1912, 1382), (1678, 1382)], None, 1.0, grad=oven_glow)
    for bx, by, br in ((1740, 1300, 52), (1848, 1310, 46)):
        ellipse(cv, bx, by, br, br * 0.62, (150, 74, 34), 0.85)
        ellipse(cv, bx - 8, by - 14, br * 0.5, br * 0.3, (206, 118, 58), 0.9)
    poly_fill(cv, [(1678, 1362), (1912, 1362), (1912, 1374), (1678, 1374)], (70, 46, 44), 1.0)
    # door handle
    poly_fill(cv, [(1648, 1060), (1672, 1060), (1672, 1430), (1648, 1430)], (210, 176, 140), 1.0)
    ellipse(cv, 1660, 1058, 26, 26, (238, 206, 162), 1.0)
    # warm light spill on the floor from the oven
    poly_fill(cv, [(1420, 1660), (2048, 1660), (2048, 2048), (1300, 2048)], (255, 178, 110), 0.10)

    # ---------------- robot ----------------
    cream = (248, 244, 236)
    cream_hi = (255, 253, 248)
    shade = (214, 208, 202)
    slate = (78, 92, 116)

    # feet
    o_ellipse(868, 1650, 100, 44, shade)
    o_ellipse(1180, 1650, 100, 44, shade)
    o_ellipse(868, 1644, 78, 32, cream_hi)
    o_ellipse(1180, 1644, 78, 32, cream_hi)

    # body silhouette then fill (one friendly egg shape)
    body_pts = []
    body_pts += arc_pts(1024, 1290, 300, 300, 3.2, 0.06, 24)
    body_pts += arc_pts(1024, 1400, 330, 330, 0.06, 3.08, 40)
    o_poly(body_pts, cream)
    # soft side + bottom shading
    ellipse(cv, 790, 1360, 60, 210, shade, 0.55)
    ellipse(cv, 1258, 1360, 60, 210, shade, 0.55)
    ellipse(cv, 1024, 1540, 262, 110, shade, 0.5)
    ellipse(cv, 1024, 1552, 216, 82, cream, 0.92)
    # head: one big dome, overlapping the body top
    o_ellipse(1024, 860, 340, 320, cream)
    ellipse(cv, 740, 900, 66, 240, shade, 0.6)
    ellipse(cv, 1308, 900, 66, 240, shade, 0.6)
    ellipse(cv, 1024, 1130, 310, 110, shade, 0.55)
    ellipse(cv, 1024, 1108, 258, 84, cream, 0.92)
    ellipse(cv, 920, 620, 210, 100, cream_hi, 0.75)

    # face plate
    o_ellipse(1024, 900, 252, 226, (254, 252, 248))

    # eyes: big glossy, gazing down at the loaf
    for ex in (936, 1112):
        o_ellipse(ex, 916, 66, 74, slate)
        ellipse(cv, ex, 918, 54, 62, (30, 38, 56), 1.0)
        ellipse(cv, ex - 18, 892, 22, 24, (255, 255, 255), 0.95)
        ellipse(cv, ex + 20, 940, 11, 12, (255, 255, 255), 0.6)
    # brows
    poly_fill(cv, [(872, 800), (986, 780), (988, 802), (874, 822)], (72, 84, 104), 1.0)
    poly_fill(cv, [(1062, 780), (1176, 800), (1174, 822), (1060, 802)], (72, 84, 104), 1.0)
    # proud open smile
    smile = arc_pts(1024, 990, 80, 64, 0.35, 2.79, 22)
    smile += list(reversed(arc_pts(1024, 994, 80, 38, 2.79, 0.35, 18)))
    poly_fill(cv, smile, (76, 62, 66), 1.0)
    ellipse(cv, 1024, 1026, 42, 22, (233, 138, 130), 1.0)
    # rosy cheeks + flour smudges
    ellipse(cv, 844, 990, 44, 30, (240, 168, 150), 0.65)
    ellipse(cv, 1204, 990, 44, 30, (240, 168, 150), 0.65)
    ellipse(cv, 854, 978, 18, 12, (255, 255, 252), 0.9)
    ellipse(cv, 1194, 980, 14, 10, (255, 255, 252), 0.9)
    # ear bolts
    o_ellipse(688, 920, 38, 38, shade)
    o_ellipse(1360, 920, 38, 38, shade)

    # chef hat sitting on the head
    hat_pts = []
    hat_pts += arc_pts(980, 620, 220, 196, 3.4, 6.0, 30)
    hat_pts += arc_pts(1124, 566, 152, 152, 4.0, 5.6, 20)
    hat_pts += arc_pts(1206, 656, 132, 132, 4.7, 6.5, 20)
    hat_pts += arc_pts(990, 710, 256, 124, 6.0, 3.3, 30)
    o_poly(hat_pts, cream_hi)
    ellipse(cv, 920, 540, 124, 94, (255, 255, 255), 0.9)
    ellipse(cv, 1104, 520, 102, 84, (255, 255, 255), 0.8)
    ellipse(cv, 1212, 608, 84, 72, (240, 236, 232), 0.85)
    # hat band
    poly_fill(cv, [(786, 712), (1224, 692), (1230, 774), (782, 796)], (232, 228, 224), 1.0)
    poly_fill(cv, [(786, 712), (1224, 692), (1222, 712), (788, 732)], cream_hi, 1.0)

    # antenna curl above the hat
    coil = []
    for i in range(40):
        t = i / 39
        coil.append((1024 + 28 * math.sin(t * 3 * math.pi), 520 - t * 120))
    for i in range(39):
        poly_fill(cv, capsule_pts(coil[i], coil[i + 1], 10), OUT, 1.0)
        poly_fill(cv, capsule_pts(coil[i], coil[i + 1], 6), (150, 160, 176), 1.0)
    o_ellipse(1024, 386, 26, 26, (232, 120, 96))

    # arms cradling the loaf
    arm_l = bezier_pts((796, 1260), (680, 1370), (754, 1510), (884, 1532), 22)
    arm_r = bezier_pts((1252, 1260), (1368, 1370), (1294, 1510), (1164, 1532), 22)
    for i in range(len(arm_l) - 1):
        poly_fill(cv, capsule_pts(arm_l[i], arm_l[i + 1], 56), OUT, 1.0)
        poly_fill(cv, capsule_pts(arm_l[i], arm_l[i + 1], 44), cream, 1.0)
        poly_fill(cv, capsule_pts(arm_r[i], arm_r[i + 1], 56), OUT, 1.0)
        poly_fill(cv, capsule_pts(arm_r[i], arm_r[i + 1], 44), cream, 1.0)
    # hands: striped oven mitts gripping the loaf
    for hx, hy in ((880, 1560), (1168, 1560)):
        o_ellipse(hx, hy, 78, 64, (226, 118, 96))
        ellipse(cv, hx, hy - 6, 58, 48, (240, 142, 116), 1.0)
        for sgy in (-30, 0, 30):
            ellipse(cv, hx, hy + sgy, 58, 8, (255, 236, 220), 0.75)
    # shoulder pads
    o_ellipse(812, 1252, 82, 66, cream_hi)
    o_ellipse(1236, 1252, 82, 66, cream_hi)

    # ---------------- THE LOPSIDED SOURDOUGH ----------------
    loaf_raw = [
        (800, 1500),
        (788, 1396), (798, 1244),
        (826, 1128), (892, 1058),
        (968, 1030), (1046, 1056),
        (1122, 1108), (1180, 1180),
        (1224, 1270), (1244, 1380),
        (1246, 1470),
        (1168, 1516), (1030, 1530),
        (908, 1524),
    ]
    loaf = rot_pts(loaf_raw, 1024, 1330, -0.14)
    ltop = min(p[1] for p in loaf)
    lbot = max(p[1] for p in loaf)

    def crust(x, y):
        t = max(0.0, min(1.0, (y - ltop) / max(1, (lbot - ltop))))
        return lerp((242, 186, 104), (174, 104, 50), t ** 0.8)

    lcxx = sum(p[0] for p in loaf) / len(loaf)
    lcy = sum(p[1] for p in loaf) / len(loaf)
    grown = []
    for x, y in loaf:
        dx, dy = x - lcxx, y - lcy
        n = (dx * dx + dy * dy) ** 0.5 or 1.0
        grown.append((x + dx / n * 16, y + dy / n * 16))
    poly_fill(cv, grown, OUT, 1.0)
    poly_fill(cv, loaf, None, 1.0, grad=crust)
    ear_raw = [(828, 1264), (888, 1178), (968, 1148), (1042, 1162), (976, 1192),
               (898, 1218), (856, 1286)]
    poly_fill(cv, rot_pts(ear_raw, 1024, 1330, -0.14), (250, 206, 128), 0.9)
    for s0, s1 in [((880, 1300), (1010, 1240)), ((990, 1360), (1130, 1300)), ((940, 1440), (1080, 1384))]:
        a, b = rot_pts([s0, s1], 1024, 1330, -0.14)
        stroke(cv, [a, b], 15, (140, 80, 40))
    for fx, fy, fr in [(900, 1216, 24), (976, 1198, 18), (1052, 1214, 20), (864, 1268, 15), (1008, 1338, 16)]:
        (fx2, fy2), = rot_pts([(fx, fy)], 1024, 1330, -0.14)
        ellipse(cv, fx2, fy2, fr, fr * 0.7, (252, 250, 244), 0.85)
    und_raw = [(842, 1470), (1116, 1494), (1236, 1430), (1246, 1380), (1244, 1444),
               (1136, 1502), (896, 1510)]
    poly_fill(cv, rot_pts(und_raw, 1024, 1330, -0.14), (130, 68, 34), 0.5)

    # ---------------- steam wisps beside the loaf (not over the face) ----------------
    for sx, amp, ph in ((760, 20, 0.0), (1300, 24, 1.7)):
        path = []
        for i in range(22):
            t = i / 21
            path.append((sx + amp * math.sin(ph + t * 4.4), 1300 - t * 240))
        for i in range(len(path) - 1):
            r = 14 - 7 * (i / len(path))
            poly_fill(cv, capsule_pts(path[i], path[i + 1], r), (255, 255, 252), 0.14)

    # ---------------- flour dust ----------------
    _r = 12345
    for cx0, cy0, n in [(980, 580, 30), (812, 1240, 16), (1236, 1240, 16),
                        (1024, 790, 18), (980, 560, 20)]:
        for _ in range(n):
            _r = (1103515245 * _r + 12345) % 2147483648
            dx = (_r % 200) - 100
            _r = (1103515245 * _r + 12345) % 2147483648
            dy = (_r % 160) - 80
            _r = (1103515245 * _r + 12345) % 2147483648
            s = 3 + _r % 6
            ellipse(cv, cx0 + dx * 1.5, cy0 + dy * 1.2, s * SS, s * SS, (255, 255, 250), 0.85)
    for _ in range(36):
        _r = (1103515245 * _r + 12345) % 2147483648
        x = 320 + (_r % 640)
        _r = (1103515245 * _r + 12345) % 2147483648
        y = 260 + (_r % 900)
        _r = (1103515245 * _r + 12345) % 2147483648
        s = 2 + _r % 5
        ellipse(cv, x * SS, y * SS, s * SS, s * SS, (255, 250, 238), 0.6)
    for px, py, pr, pa in [(740, 1660, 90, 0.55), (844, 1684, 60, 0.6), (676, 1694, 44, 0.5)]:
        ellipse(cv, px, py, pr * SS, pr * 0.6 * SS, (255, 254, 250), pa)

    # ---------------- vignette ----------------
    for cxv, cyv in [(0, 0), (W, 0), (0, H), (W, H)]:
        ellipse(cv, cxv, cyv, 1150, 1150, (40, 60, 66), 0.05)
        ellipse(cv, cxv, cyv, 850, 850, (36, 56, 62), 0.06)
        ellipse(cv, cxv, cyv, 560, 560, (32, 52, 60), 0.06)

    # ---------------- downsample + write PNG ----------------
    downsample_and_save(cv, os.path.join(OUT_DIR, "entry.png"))


def capsule_pts(p0, p1, r, n=12):
    import math
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = -dy / L, dx / L
    a0 = math.atan2(uy, ux)
    pts = []
    for i in range(n + 1):
        t = a0 + math.pi * i / n
        pts.append((p1[0] + r * math.cos(t), p1[1] + r * math.sin(t)))
    for i in range(n + 1):
        t = a0 + math.pi + math.pi * i / n
        pts.append((p0[0] + r * math.cos(t), p0[1] + r * math.sin(t)))
    return pts


def stroke(cv, pts, r, color, shade_color=None):
    for i in range(len(pts) - 1):
        poly_fill(cv, capsule_pts(pts[i], pts[i + 1], r), color, 1.0)
    caps = [capsule_pts(pts[0], pts[0], r)] if len(pts) == 1 else []
    for p in (pts[0], pts[-1]):
        ellipse(cv, p[0], p[1], r, r, color, 1.0)


def bezier_pts(p0, p1, p2, p3, n=20):
    out = []
    for i in range(n + 1):
        t = i / n
        mt = 1 - t
        x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
        y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
        out.append((x, y))
    return out


def downsample_and_save(cv, path):
    w2, h2 = cv.w // SS, cv.h // SS
    img = bytearray(w2 * h2 * 3)
    src = cv.buf
    k = 0
    for y in range(h2):
        row0 = (y * 2 * cv.w) * 3
        row1 = row0 + cv.w * 3
        for x in range(w2):
            i0 = row0 + x * 6
            i1 = row1 + x * 6
            r = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            g = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            b = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
            img[k] = r; img[k + 1] = g; img[k + 2] = b
            k += 3

    # PNG with adaptive per-row filtering to stay under the 1 MiB gate
    raw = bytearray()
    stride = w2 * 3
    prev = bytes(stride)
    for y in range(h2):
        row = bytes(img[y * stride:(y + 1) * stride])
        # filter 2 (Up) is a good default for smooth gradients; try 0 too
        up = bytes((row[i] - prev[i]) & 255 for i in range(stride))
        none = row
        # pick smaller when zlib-compressed cheap heuristic: sum of abs values
        if sum(up) < sum(none):
            raw.append(2)
            raw += up
        else:
            raw.append(0)
            raw += none
        prev = row
    comp = zlib.compress(bytes(raw), 7)

    import struct
    def write_png(f):
        f.write(b'\x89PNG\r\n\x1a\n')
        ihdr = struct.pack('>IIBBBBB', w2, h2, 8, 2, 0, 0, 0)
        for tag, data in ((b'IHDR', ihdr), (b'IDAT', comp), (b'IEND', b'')):
            f.write(struct.pack('>I', len(data)))
            f.write(tag)
            f.write(data)
            f.write(struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        write_png(f)


if __name__ == '__main__':
    main()
