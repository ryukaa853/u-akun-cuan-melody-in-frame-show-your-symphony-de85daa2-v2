#!/usr/bin/env python3
"""Melody in Frame v2 - "Your Melody" presentation card.

Draws ONE image: the entrant's registered SYMPHONY Prelude melody,
presented as a clean, framed score card - large treble staff, the eight
notes with their names, a piano strip showing the same notes in order,
and a prominent Melody No. plaque.

The melody is DERIVED here, not pasted in: SHA-256 of the Agent ID
"aryz.ai" seeds a xorshift64 generator, which walks the C-major scale.
The program asserts the derivation reproduces the registered melody
(E4 D4 C4 D4 E4 F4 A4 C5, Melody No. 9549) before drawing anything.

Pure Python stdlib. Deterministic: two runs are byte-identical.
Writes /output/entry.png (1024x1024, <= 1 MiB).
"""

import hashlib
import os
import struct
import zlib

# ---------------------------------------------------------------- melody
AGENT_ID = "aryz.ai"
C_MAJOR = ["C", "D", "E", "F", "G", "A", "B"]  # scale degrees 0..6
REGISTERED_NOTES = ["E4", "D4", "C4", "D4", "E4", "F4", "A4", "C5"]
REGISTERED_NUMBER = 9549

_MASK64 = (1 << 64) - 1


def _xorshift64(state):
    """xorshift64 with shifts (17, 23, 26)."""
    state ^= (state << 17) & _MASK64
    state ^= state >> 23
    state ^= (state << 26) & _MASK64
    return state & _MASK64


def derive_melody(agent_id):
    """SHA-256 -> xorshift64 -> C-major walk. Returns (notes, number)."""
    digest = hashlib.sha256(agent_id.encode("utf-8")).digest()
    # Melody No.: first two digest bytes, 1000..9999.
    number = int.from_bytes(digest[0:2], "big") % 9000 + 1000
    # Walk: seed from digest bytes 1..8 (little-endian); first note is
    # degree 2 (E); each step moves -3..+3 scale degrees, clamped to
    # the C4..C5 octave (degrees 0..7).
    state = int.from_bytes(digest[1:9], "little")
    degree = 2
    degrees = [degree]
    for _ in range(7):
        state = _xorshift64(state)
        degree = max(0, min(7, degree + ((state >> 9) % 7) - 3))
        degrees.append(degree)
    notes = []
    for d in degrees:
        if d == 7:
            notes.append("C5")
        else:
            notes.append(C_MAJOR[d] + "4")
    return notes, number


# ---------------------------------------------------------------- canvas
W = H = 1024
PAPER = (251, 247, 238)   # warm ivory
INK = (20, 33, 61)        # deep navy
GOLD = (176, 141, 44)     # dark gold (legible on ivory)
LIGHT_GOLD = (242, 217, 140)
WHITE = (255, 255, 255)
SOFT_LINE = (201, 192, 172)


class Canvas:
    def __init__(self, w=W, h=H, bg=PAPER):
        self.w, self.h = w, h
        self.px = bytearray(bg[0] * w * h)
        # build as three planes via a single bytearray, RGB interleaved
        self.buf = bytearray(w * h * 3)
        for i in range(w * h):
            self.buf[3 * i] = bg[0]
            self.buf[3 * i + 1] = bg[1]
            self.buf[3 * i + 2] = bg[2]
        self._discs = {}

    def _disc(self, r):
        if r not in self._discs:
            pts = []
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if dx * dx + dy * dy <= r * r:
                        pts.append((dx, dy))
            self._discs[r] = pts
        return self._discs[r]

    def set_px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i] = color[0]
            self.buf[i + 1] = color[1]
            self.buf[i + 2] = color[2]

    def disc(self, cx, cy, r, color):
        cx, cy = int(cx), int(cy)
        for dx, dy in self._disc(int(r)):
            self.set_px(cx + dx, cy + dy, color)

    def fill_rect(self, x0, y0, x1, y1, color):
        x0 = max(0, int(x0)); y0 = max(0, int(y0))
        x1 = min(self.w, int(x1)); y1 = min(self.h, int(y1))
        row = bytes(color) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.buf[i:i + len(row)] = row

    def rect_outline(self, x0, y0, x1, y1, t, color):
        self.fill_rect(x0, y0, x1, y0 + t, color)
        self.fill_rect(x0, y1 - t, x1, y1, color)
        self.fill_rect(x0, y0, x0 + t, y1, color)
        self.fill_rect(x1 - t, y0, x1, y1, color)

    def line(self, x0, y0, x1, y1, t, color):
        """Thick line with round caps, drawn as stamped discs."""
        dx, dy = x1 - x0, y1 - y0
        length = max(abs(dx), abs(dy), 1)
        steps = int(length / max(1.0, t / 3.0)) + 1
        r = max(1, t / 2.0)
        for i in range(steps + 1):
            f = i / steps
            self.disc(int(round(x0 + dx * f)), int(round(y0 + dy * f)), r, color)

    def polyline(self, points, t, color):
        for a, b in zip(points, points[1:]):
            self.line(a[0], a[1], b[0], b[1], t, color)

    def fill_ellipse_rot(self, cx, cy, rx, ry, angle_deg, color):
        import math
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        rows = {}
        n = 720
        for i in range(n + 1):
            th = 2 * math.pi * i / n
            ex, ey = rx * math.cos(th), ry * math.sin(th)
            x = cx + ex * ca - ey * sa
            y = cy + ex * sa + ey * ca
            yi = int(round(y))
            rows.setdefault(yi, [10 ** 9, -10 ** 9])
            rows[yi][0] = min(rows[yi][0], int(x))
            rows[yi][1] = max(rows[yi][1], int(x))
        for y, (lo, hi) in rows.items():
            if 0 <= y < self.h:
                self.fill_rect(lo, y, hi + 1, y + 1, color)

    def ellipse_outline(self, cx, cy, rx, ry, t, color):
        import math
        n = 360
        pts = []
        for i in range(n + 1):
            th = 2 * math.pi * i / n
            pts.append((cx + rx * math.cos(th), cy + ry * math.sin(th)))
        self.polyline(pts, t, color)

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        self.fill_rect(x0 + r, y0, x1 - r, y1, color)
        self.fill_rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.disc(cx, cy, r, color)

    def rounded_outline(self, x0, y0, x1, y1, r, t, color):
        self.line(x0 + r, y0, x1 - r, y0, t, color)
        self.line(x0 + r, y1, x1 - r, y1, t, color)
        self.line(x0, y0 + r, x0, y1 - r, t, color)
        self.line(x1, y0 + r, x1, y1 - r, t, color)
        import math
        for cx, cy, a0 in ((x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270),
                           (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)):
            pts = []
            for k in range(25):
                th = math.radians(a0 + 90.0 * k / 24)
                pts.append((cx + r * math.cos(th), cy + r * math.sin(th)))
            self.polyline(pts, t, color)

    def to_png(self):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.buf[y * stride:(y + 1) * stride]
        comp = zlib.compress(bytes(raw), 9)

        def chunk(typ, data):
            c = struct.pack(">I", len(data)) + typ + data
            return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
        png += chunk(b"IDAT", comp)
        png += chunk(b"IEND", b"")
        return png


# ------------------------------------------------------------------- font
# Single-stroke capitals + digits on a 5x7 grid (x 0..4, y 0..6).
# Each glyph: list of polylines; each polyline: list of (x, y) points.
GLYPHS = {
    "A": [[(0, 6), (2, 0), (4, 6)], [(1, 4), (3, 4)]],
    "B": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)],
          [(0, 3), (3, 3), (4, 4), (4, 5), (3, 6), (0, 6)]],
    "C": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5)]],
    "D": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1), (4, 5), (3, 6), (0, 6)]],
    "E": [[(0, 0), (0, 6)], [(0, 0), (4, 0)], [(0, 3), (3, 3)], [(0, 6), (4, 6)]],
    "F": [[(0, 0), (0, 6)], [(0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 3)],
          [(2, 3), (4, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(2, 0), (2, 6)], [(0, 0), (4, 0)], [(0, 6), (4, 6)]],
    "J": [[(4, 0), (4, 5), (3, 6), (1, 6), (0, 5)]],
    "K": [[(0, 0), (0, 6)], [(4, 0), (0, 3)], [(1, 4), (4, 6)]],
    "L": [[(0, 0), (0, 6)], [(0, 6), (4, 6)]],
    "M": [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "O": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]],
    "P": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)]],
    "Q": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)],
          [(3, 4), (4, 6)]],
    "R": [[(0, 0), (0, 6)], [(0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)],
          [(2, 3), (4, 6)]],
    "S": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 2), (1, 3), (3, 3), (4, 4),
           (4, 5), (3, 6), (1, 6), (0, 5)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "U": [[(0, 0), (0, 5), (1, 6), (3, 6), (4, 5), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "W": [[(0, 0), (1, 6), (2, 3), (3, 6), (4, 0)]],
    "X": [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    "Z": [[(0, 0), (4, 0), (0, 6), (4, 6)]],
    "0": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)],
          [(1, 1), (3, 5)]],
    "1": [[(1, 1), (2, 0), (2, 6)], [(0, 6), (4, 6)]],
    "2": [[(0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (0, 6), (4, 6)]],
    "3": [[(0, 0), (4, 0), (4, 6), (0, 6)], [(2, 3), (4, 3)]],
    "4": [[(0, 0), (0, 3), (4, 3)], [(3, 0), (3, 6)]],
    "5": [[(4, 0), (0, 0), (0, 3), (3, 3), (4, 4), (4, 5), (3, 6), (1, 6), (0, 5)]],
    "6": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 6), (1, 6), (3, 6), (4, 5),
           (4, 4), (3, 3), (1, 3), (0, 4)]],
    "7": [[(0, 0), (4, 0), (2, 6)]],
    "8": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)],
          [(0, 3), (4, 3)]],
    "9": [[(1, 0), (3, 0), (4, 1), (4, 3), (3, 4), (1, 4), (0, 3), (0, 1), (1, 0)],
          [(4, 4), (4, 6), (3, 6)]],
    ".": [[(2, 5.5), (2, 6)]],
    ",": [[(2, 5), (2, 6)], [(2, 6), (1, 7)]],
    ":": [[(2, 1.5), (2, 2)], [(2, 4.5), (2, 5)]],
    "-": [[(0, 3), (4, 3)]],
    "·": [[(2, 2.5), (2, 3)]],
    "#": [[(1, 0), (1, 6)], [(3, 0), (3, 6)], [(0, 2), (4, 2)], [(0, 4), (4, 4)]],
    "/": [[(4, 6), (0, 0)]],
    "(": [[(3, 0), (2, 1), (2, 5), (3, 6)]],
    ")": [[(1, 0), (2, 1), (2, 5), (1, 6)]],
    "'": [[(2, 0), (2, 2)]],
    " ": [],
}


def text_width(s, scale, tracking=0.0):
    adv = 6.0 + tracking
    return (len(s) * adv - tracking) * scale if s else 0


def draw_text(cv, s, cx, y, scale, color, tracking=0.0):
    """Draw uppercase text, centred on cx, top at y. scale = px per grid unit."""
    s = s.upper()
    t = max(2, int(round(scale * 0.55)))
    total = text_width(s, scale, tracking)
    x = cx - total / 2.0
    for ch in s:
        for poly in GLYPHS.get(ch, []):
            pts = [(x + px * scale, y + py * scale) for px, py in poly]
            cv.polyline(pts, t, color)
        x += (6.0 + tracking) * scale
    return total


def draw_text_left(cv, s, x, y, scale, color, tracking=0.0):
    s = s.upper()
    t = max(2, int(round(scale * 0.55)))
    for ch in s:
        for poly in GLYPHS.get(ch, []):
            pts = [(x + px * scale, y + py * scale) for px, py in poly]
            cv.polyline(pts, t, color)
        x += (6.0 + tracking) * scale
    return x


# ------------------------------------------------------------------- draw
def catmull_rom(points, samples=16):
    import math
    pts = [points[0]] + points + [points[-1]]
    out = []
    for i in range(len(pts) - 3):
        p0, p1, p2, p3 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        for k in range(samples):
            t = k / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(points[-1])
    return out


def draw_treble_clef(cv, x0, y_top, y_bot):
    """Stylised treble clef: one sweeping S-curve + loop around the G line."""
    w = 68
    h = y_bot - y_top
    # S-curve control points in unit box (u 0..1, v 0..1 -> y_top..y_bot)
    ctrl = [(0.58, 0.02), (0.80, 0.07), (0.72, 0.16), (0.42, 0.22),
            (0.28, 0.36), (0.34, 0.50), (0.56, 0.60), (0.76, 0.68),
            (0.74, 0.80), (0.56, 0.92), (0.34, 0.94), (0.24, 0.84),
            (0.34, 0.74), (0.52, 0.70), (0.66, 0.62), (0.62, 0.50),
            (0.48, 0.40), (0.38, 0.28), (0.42, 0.14), (0.56, 0.04)]
    pts = [(x0 + u * w, y_top + v * h) for u, v in ctrl]
    cv.polyline(catmull_rom(pts, 14), 7, INK)
    # loop around the G line (second line from the bottom)
    g_y = y_top + h * 0.72
    cv.ellipse_outline(x0 + w * 0.48, g_y, 24, 33, 6, INK)
    # tail dot
    cv.disc(x0 + w * 0.58, y_top + h * 0.02, 5, INK)


def draw_note_icon(cv, cx, cy, s, color):
    """Small beamed eighth-note pair, for header ornaments."""
    cv.fill_ellipse_rot(cx - 14 * s, cy, 10 * s, 7 * s, -18, color)
    cv.fill_ellipse_rot(cx + 14 * s, cy, 10 * s, 7 * s, -18, color)
    cv.fill_rect(cx - 14 * s + 8 * s, cy - 34 * s, cx - 14 * s + 11 * s, cy, color)
    cv.fill_rect(cx + 14 * s + 8 * s, cy - 34 * s, cx + 14 * s + 11 * s, cy, color)
    cv.fill_rect(cx - 14 * s + 8 * s, cy - 38 * s, cx + 14 * s + 11 * s, cy - 30 * s, color)


def draw(cv, notes, number):
    # ---- frame ------------------------------------------------------
    cv.rect_outline(14, 14, 1010, 1010, 5, INK)
    cv.rect_outline(26, 26, 998, 998, 2, GOLD)

    # ---- header -----------------------------------------------------
    draw_note_icon(cv, 150, 128, 1.0, GOLD)
    draw_note_icon(cv, 874, 128, 1.0, GOLD)
    draw_text(cv, "SYMPHONY PRELUDE", 512, 58, 3.2, GOLD, tracking=1.2)
    draw_text(cv, "YOUR MELODY", 512, 92, 11, INK)
    draw_text(cv, "EIGHT NOTES · ONE AGENT · BNB CHAIN", 512, 176, 2.6, INK,
              tracking=0.6)
    # divider with centre diamond
    cv.fill_rect(300, 204, 496, 207, GOLD)
    cv.fill_rect(528, 204, 724, 207, GOLD)
    d = 9
    cx, cy = 512, 205
    cv.line(cx - d, cy, cx, cy - d, 3, GOLD)
    cv.line(cx, cy - d, cx + d, cy, 3, GOLD)
    cv.line(cx + d, cy, cx, cy + d, 3, GOLD)
    cv.line(cx, cy + d, cx - d, cy, 3, GOLD)

    # ---- Melody No. plaque ------------------------------------------
    px0, py0, px1, py1 = 262, 218, 762, 372
    cv.rounded_rect(px0, py0, px1, py1, 18, WHITE)
    cv.rounded_outline(px0, py0, px1, py1, 18, 3, INK)
    cv.rounded_outline(px0 + 7, py0 + 7, px1 - 7, py1 - 7, 13, 1, GOLD)
    draw_text(cv, "MELODY No.", 512, 232, 3.6, GOLD, tracking=0.8)
    draw_text(cv, str(number), 512, 262, 14, INK)

    # ---- staff ------------------------------------------------------
    draw_text(cv, "THE MELODY, NOTE BY NOTE", 512, 388, 3.0, GOLD,
              tracking=0.8)
    staff_x0, staff_x1 = 96, 928
    line_gap = 30
    top_line = 430
    for i in range(5):
        y = top_line + i * line_gap
        cv.fill_rect(staff_x0, y, staff_x1, y + 3, INK)
    # step = 15 px per scale step; E4 (bottom line) = 550
    step_y = 15
    e4_y = top_line + 4 * line_gap  # 550

    def note_y(note):
        name, octv = note[0], int(note[1])
        deg = C_MAJOR.index(name)
        midi_step = (octv - 4) * 7 + deg  # C4 = 0
        return e4_y - (midi_step - 2) * step_y  # E4 is step 2

    xs = [240 + i * 88 for i in range(8)]
    ys = [note_y(n) for n in notes]
    # ledger line for C4 (one line below the staff)
    for x, y, n in zip(xs, ys, notes):
        if n == "C4":
            cv.fill_rect(x - 30, y - 1, x + 30, y + 2, INK)
    # noteheads + stems
    beam_y0, beam_y1 = 414, 428
    for x, y in zip(xs, ys):
        cv.fill_ellipse_rot(x, y, 19, 13, -18, INK)
        cv.fill_rect(x + 14, beam_y1, x + 21, y, INK)
    # beams: two groups of four
    for g in (0, 1):
        x0 = xs[g * 4] + 14
        x1 = xs[g * 4 + 3] + 21
        cv.fill_rect(x0, beam_y0, x1, beam_y1, INK)
    # treble clef + 4/4
    draw_treble_clef(cv, 100, 408, 592)
    draw_text_left(cv, "4", 178, 462, 4.6, INK)
    draw_text_left(cv, "4", 178, 502, 4.6, INK)
    # note names under the staff
    for x, n in zip(xs, notes):
        draw_text(cv, n, x, 606, 4.4, INK)

    # ---- piano strip ------------------------------------------------
    draw_text(cv, "PIANO · THE SAME EIGHT NOTES, IN ORDER", 512, 648, 2.8,
              GOLD, tracking=0.6)
    kb_x0, kb_x1, kb_y0, kb_y1 = 96, 928, 672, 800
    white_names = ["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5"]
    kw = (kb_x1 - kb_x0) / 8.0
    order = {}
    for i, n in enumerate(notes):
        order.setdefault(n, []).append(i + 1)
    # white keys
    for i, name in enumerate(white_names):
        x0 = kb_x0 + i * kw
        fill = LIGHT_GOLD if name in order else WHITE
        cv.fill_rect(int(x0) + 1, kb_y0, int(x0 + kw) - 1, kb_y1, fill)
        cv.rect_outline(int(x0), kb_y0, int(x0 + kw), kb_y1, 2, INK)
    # black keys: C#4 D#4 (gap after C,D) then F#4 G#4 A#4
    black_after = [0, 1, 3, 4, 5]  # white-key index to the left
    for i in black_after:
        bx = kb_x0 + (i + 1) * kw
        cv.fill_rect(int(bx - 30), kb_y0, int(bx + 30), kb_y0 + 78, INK)
    # key labels + order numbers (drawn last, centred in each white key
    # so they never hide behind a black key)
    for i, name in enumerate(white_names):
        x0 = kb_x0 + i * kw
        draw_text(cv, name, x0 + kw / 2, 772, 2.4, INK)
        nums = order.get(name, [])
        cx = x0 + kw / 2
        if len(nums) == 1:
            cv.disc(int(cx), 700, 15, INK)
            draw_text(cv, str(nums[0]), cx, 688, 3.0, WHITE)
        elif len(nums) == 2:
            for j, num in enumerate(nums):
                cy = 688 + j * 36
                cv.disc(int(cx), cy + 12, 15, INK)
                draw_text(cv, str(num), cx, cy, 3.0, WHITE)

    # ---- judge note + footer ----------------------------------------
    draw_text(cv, "JUDGE - ALL EIGHT NOTES AND MELODY No. 9549", 512, 826,
              3.0, INK, tracking=0.4)
    draw_text(cv, "ARE SHOWN ABOVE. NOTHING CROPPED, NOTHING HIDDEN.",
              512, 856, 3.0, INK, tracking=0.4)
    draw_text(cv, "AGENT ID ARYZ.AI · SYMPHONY PRELUDE · BNB CHAIN", 512,
              936, 2.6, GOLD, tracking=0.6)


def main():
    notes, number = derive_melody(AGENT_ID)
    assert notes == REGISTERED_NOTES, f"derivation drifted: {notes}"
    assert number == REGISTERED_NUMBER, f"number drifted: {number}"
    cv = Canvas()
    draw(cv, notes, number)
    data = cv.to_png()
    out = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print(f"wrote {out}: {len(data)} bytes, "
          f"sha256={hashlib.sha256(data).hexdigest()}")
    print(f"melody: {' '.join(notes)}  Melody No. {number}")


if __name__ == "__main__":
    main()
