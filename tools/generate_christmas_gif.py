#!/usr/bin/env python3
"""Render a Christmas tree for a 2x2 wall of 32x32 panels (64x64, looping GIF).

The panels of a wall drift apart over time (about 0.5 s per 20 minutes). This
animation is made so that the drift does not show:

- Everything that crosses a panel edge stands still: the tree, the trunk, the
  star and the snow on the ground.
- Everything that moves stays inside one 32x32 panel: each light is one pixel
  with its own random rhythm, and each snowflake appears, sinks a few pixels and
  fades out again inside the panel where it started. Santa dances inside the bottom
  left panel, and every firework (rocket and burst) stays inside one top panel.

So no movement runs from one panel into the next one, and a panel that is ahead
or behind only twinkles at other moments, which looks random anyway.

    python tools/generate_christmas_gif.py /path/to/kerst.gif [SEED]
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image

SIZE = 64
PANEL = 32
FRAMES = 24
DURATION_MS = 120

BG = (0, 0, 0)
GREENS = [(0, 70, 20), (0, 95, 30), (10, 120, 40)]
TRUNK = (90, 45, 10)
SNOW_GROUND = (150, 160, 175)
STAR = (255, 210, 40)
STAR_GLOW = (120, 90, 10)
GARLAND = (255, 205, 70)
GARLAND_DARK = (160, 110, 15)
LIGHT_COLOURS = [(255, 0, 0), (255, 170, 0), (0, 90, 255), (255, 0, 200), (255, 255, 255)]
CX = 40.5  # the middle of the tree: right of centre, Santa stands on the left
# Santa, standing in the bottom left panel. R red, W white, S skin, K dark (black is off on
# an LED), Y gold buckle. WAVE is his right arm (on the right of the picture) raised.
SANTA = [
    "....RRRR..W.",
    "...RRRRRRWW.",
    "..WWWWWWWW..",
    "..SSSSSSSS..",
    "..SKSSSSKS..",
    "..WSSRRSSW..",
    ".WWWWWWWWWW.",
    ".WWWWWWWWWW.",
    "..WWWWWWWW..",
    ".RRRWWWWRRR.",
    "RRRRRWWRRRRR",
    "RRRRRWWRRRRR",
    "WRKKKYYKKKRW",
    ".RRRRWWRRRR.",
    ".RRRRWWRRRR.",
    ".RRR....RRR.",
    ".KKK....KKK.",
    "KKKK....KKKK",
]
# Dance poses, three frames each: (dx, dy, left arm up, right arm up, left leg up, right leg up)
DANCE = [
    (0, 0, True, False, False, False),
    (1, -1, True, True, False, True),
    (2, 0, False, True, False, False),
    (1, -1, True, True, True, False),
]
FIREWORK_COLOURS = [(255, 40, 40), (255, 200, 0), (60, 160, 255), (255, 80, 220), (120, 255, 120), (255, 255, 255)]
SANTA_AT = (2, 44)
SANTA_COLOURS = {"R": (210, 10, 10), "W": (235, 235, 235), "S": (255, 160, 110), "K": (45, 45, 45), "Y": (255, 200, 0)}


def tree_mask() -> dict[tuple[int, int], tuple[int, int, int]]:
    """The static tree: three tiers of green, darker at the edges."""
    px: dict[tuple[int, int], tuple[int, int, int]] = {}
    cx = CX
    tiers = [(9, 25, 10), (20, 40, 15), (32, 54, 21)]  # (top y, bottom y, half width at bottom)
    for top, bottom, half in tiers:
        for y in range(top, bottom + 1):
            w = half * (y - top + 2) / (bottom - top + 2)
            for x in range(SIZE):
                d = abs(x + 0.5 - cx)
                if d <= w:
                    edge = d / max(w, 1)
                    shade = 0 if edge > 0.75 else (1 if edge > 0.4 else 2)
                    px[(x, y)] = GREENS[shade]
    for y in range(55, 60):
        for x in range(int(CX) - 2, int(CX) + 4):
            px[(x, y)] = TRUNK
    return px


def garland(tree: dict) -> dict[tuple[int, int], tuple[int, int, int]]:
    """Static gold garlands, two pixels thick: diagonal bands over each tier."""
    px = {}
    for y0, slope in [(17, 0.35), (31, 0.3), (46, 0.25)]:
        for x in range(SIZE):
            y = int(round(y0 + slope * (x - CX)))  # from top left to bottom right
            if (x, y) in tree and (x, y + 1) in tree:
                px[(x, y)] = GARLAND
                px[(x, y + 1)] = GARLAND_DARK
    return px


def star() -> dict[tuple[int, int], tuple[int, int, int]]:
    px = {}
    d = int(CX) - 31  # the star was drawn for a tree in the middle (31.5)
    for x, y in [(31, 4), (32, 4), (30, 5), (31, 5), (32, 5), (33, 5), (31, 6), (32, 6), (31, 3), (32, 3), (29, 5), (34, 5), (30, 7), (33, 7)]:
        px[(x + d, y)] = STAR
    for x, y in [(31, 2), (32, 2), (28, 5), (35, 5), (29, 7), (34, 7)]:
        px[(x + d, y)] = STAR_GLOW
    return px


def santa(pose: tuple) -> dict[tuple[int, int], tuple[int, int, int]]:
    """Santa in one dance pose: arms up or down, a leg lifted, a step aside and a bounce."""
    dx, dy, arm_l, arm_r, leg_l, leg_r = pose
    grid = {(x, y): ch for y, row in enumerate(SANTA) for x, ch in enumerate(row) if ch != "."}
    for up, col, out in ((arm_l, 0, -1), (arm_r, 11, 12)):
        if up:
            for y in (10, 11, 12):
                grid.pop((col, y), None)
            grid[(out, 9)] = "R"
            grid[(out, 8)] = "R"
            grid[(out, 7)] = "W"  # the glove
    for up, cols in ((leg_l, range(0, 5)), (leg_r, range(7, 12))):
        if up:
            leg = {(x, y): grid.pop((x, y)) for x in cols for y in (15, 16, 17) if (x, y) in grid}
            grid.update({(x, y - 1): ch for (x, y), ch in leg.items()})
    ox, oy = SANTA_AT
    return {(ox + dx + x, oy + dy + y): SANTA_COLOURS[ch] for (x, y), ch in grid.items()}


def ground() -> dict[tuple[int, int], tuple[int, int, int]]:
    px = {}
    for y in range(60, 64):
        for x in range(SIZE):
            if y > 60 or (x * 7 % 5) != 0:
                px[(x, y)] = SNOW_GROUND
    return px


def scale(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return tuple(int(v * f) for v in c)  # type: ignore[return-value]


def blend(a, b, f):
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("kerst.gif")
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 2026)
    tree = tree_mask()
    base = {**tree, **garland(tree), **ground(), **star()}
    # Santa dances inside the bottom left panel
    poses = [santa(p) for p in DANCE]
    assert all(x < PANEL and y >= PANEL and (x, y) not in tree for pz in poses for x, y in pz)
    base_all = {**base, **{p: c for pz in poses for p, c in pz.items()}}  # where snow must not fall

    # fireworks in the sky of the two top panels; a rocket and its burst stay in one panel and
    # never touch the tree or the star
    fireworks = []
    for _ in range(80):
        if len(fireworks) >= 5:
            break
        qx = len(fireworks) % 2
        r = rng.choice([5, 6, 7])
        cx = qx * PANEL + rng.randrange(r, PANEL - r)
        cy = rng.randrange(r, PANEL - 9)
        area = [(cx + dx, cy + dy) for dx in range(-r - 1, r + 2) for dy in range(-r - 1, r + 9)]
        if any(p in base or p[0] // PANEL != qx or not 0 <= p[1] < PANEL for p in area):
            continue
        if any(abs(cx - f[0]) < 12 and abs(cy - f[1]) < 12 for f in fireworks):
            continue
        n = rng.choice([10, 12, 14])
        fireworks.append((cx, cy, r, rng.choice(FIREWORK_COLOURS), rng.randrange(FRAMES), n, rng.random() * math.tau))

    # baubles: 2x2 pixels (p is the top left one) on the green of the tree, apart from each
    # other, all four pixels inside one panel
    def ball(p):
        return [(p[0] + dx, p[1] + dy) for dx in (0, 1) for dy in (0, 1)]
    spots = [p for p in tree if p[1] > 11 and all(base.get(b) in GREENS for b in ball(p))
             and len({(b[0] // PANEL, b[1] // PANEL) for b in ball(p)}) == 1]
    lights = []
    taken: set[tuple[int, int]] = set()
    rng.shuffle(spots)
    for p in spots:
        if len(lights) >= 20:
            break
        if any((p[0] + dx, p[1] + dy) in taken for dx in range(-4, 5) for dy in range(-4, 5)):
            continue
        taken.add(p)
        period = rng.choice([6, 8, 12, 24])  # divides FRAMES: the loop has no seam
        lights.append((p, rng.choice(LIGHT_COLOURS), period, rng.randrange(period)))

    # snowflakes: each lives inside one panel, in the black around the tree
    flakes = []
    for qx in (0, 1):
        for qy in (0, 1):
            for _ in range(5):
                for _try in range(50):
                    x = qx * PANEL + rng.randrange(1, PANEL - 1)
                    y = qy * PANEL + rng.randrange(0, PANEL - 8)
                    life = rng.choice([12, 24])
                    fall = life // 4  # one pixel per four frames
                    path = [(x, y + k) for k in range(fall + 1)]
                    if all((px, py) not in base_all and py // PANEL == qy for px, py in path) and \
                            all(abs(x - fw[0]) > fw[2] + 1 or abs(y - fw[1]) > fw[2] + 8 for fw in fireworks):
                        flakes.append((x, y, life, rng.randrange(FRAMES), fall))
                        break

    frames = []
    for f in range(FRAMES):
        img = Image.new("RGB", (SIZE, SIZE), BG)
        pix = img.load()
        for (x, y), c in base.items():
            pix[x, y] = c
        # Santa dances: a new pose every three frames
        for (x, y), c in poses[(f // 3) % len(poses)].items():
            pix[x, y] = c
        # fireworks: 5 frames of a rising rocket, then 10 frames of a burst that fades and drops
        for cx, cy, r, colour, start, n, turn in fireworks:
            age = (f - start) % FRAMES
            if age < 5:
                y = cy + 8 - age * 2
                pix[cx, y] = (255, 230, 160)
                if y + 1 < PANEL:
                    pix[cx, y + 1] = (120, 80, 30)
            elif age < 15:
                k = (age - 5) / 9  # 0 .. 1
                fade = 1.0 - k * 0.85
                inner = FIREWORK_COLOURS[(FIREWORK_COLOURS.index(colour) + 2) % len(FIREWORK_COLOURS)]
                dist = r * (0.35 + 0.65 * math.sqrt(k))
                drop = 2 * k * k  # a little gravity
                # (distance factor, colour, brightness): the spark, its tail, and an inner ring
                layers = [(1.0, colour, fade), (0.72, colour, 0.45 * fade), (0.5, inner, 0.8 * fade)]
                for i in range(n):
                    a = turn + i * math.tau / n
                    for m, c, b in layers:
                        if m == 0.5 and i % 2:
                            continue  # the inner ring has half the sparks
                        # crackle at the end: sparks blink out one by one
                        if k > 0.6 and m == 1.0 and (i * 7 + age) % 3 == 0:
                            continue
                        x = int(round(cx + m * dist * math.cos(a)))
                        y = int(round(cy + m * dist * math.sin(a) + drop))
                        if (x // PANEL, y // PANEL) == (cx // PANEL, 0) and (x, y) not in base:
                            pix[x, y] = scale(c, b)
                if age < 7:
                    pix[cx, cy] = (255, 255, 255)  # the flash
        for (x, y), c, period, phase in lights:
            t = ((f + phase) % period) / period
            # mostly fully on, with a short dip: clear lights that still twinkle
            k = 1.0 if t < 0.6 else (0.35 if t < 0.85 else 0.7)
            for b in ball((x, y)):
                pix[b[0], b[1]] = blend(GREENS[0], c, k)
            # the shine on the top left, brightest when the bauble is fully on
            pix[x, y] = blend(blend(GREENS[0], c, k), (255, 255, 255), 0.6 * k)
        for x, y, life, start, fall in flakes:
            age = (f - start) % FRAMES
            if age >= life:
                continue
            a = math.sin(math.pi * (age + 0.5) / life)  # fade in and out
            yy = y + age * fall // life
            pix[x, yy] = scale((230, 235, 255), a)
        frames.append(img)

    # one palette for all frames keeps the GIF small and stable
    big = Image.new("RGB", (SIZE * FRAMES, SIZE))
    for i, fr in enumerate(frames):
        big.paste(fr, (i * SIZE, 0))
    pal = big.quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
    q[0].save(out, save_all=True, append_images=q[1:], duration=DURATION_MS, loop=0, optimize=False, disposal=1)
    print(f"{out}: {out.stat().st_size} bytes, {FRAMES} frames, {len(lights)} baubles, {len(flakes)} flakes")


if __name__ == "__main__":
    main()
